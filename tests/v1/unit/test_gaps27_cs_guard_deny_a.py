"""T-1867: round-9 probes for the PreToolUse guard, its rule text and deny-list generation.

Source slice: claude_sessions/guard_hook.py (stdin parse and match, :28-58),
claude_sessions/hookrules.py (rule text, :17-31) and claude_sessions/denygen.py
(scan_heavy :30-68, merge_deny :71-102). Worktree pv20-fxx4, tip 73228844.

Probes:
 1. guard_hook.py:34-36   empty, non-JSON and truncated stdin allow without searching (passes)
 2. guard_hook.py:37-38   a non-object payload allows (passes)
 3. guard_hook.py:39-41   a non-string command is searched as its str() form (passes)
 4. guard_hook.py:41      the matcher is the literal regex: case, spacing, quoting, separators,
                          '..', ~, $VAR, chained commands and the ^ anchor (passes)
 5. guard_hook.py:34      utf-8 stdin with a non-ASCII path is matched (control, passes)
 6. guard_hook.py:34      a UTF-8 BOM on stdin turns a blocked command into an allow (STRICT XFAIL)
 7. guard_hook.py:34      stdin read in the locale codepage misreads a non-ASCII path (STRICT XFAIL)
 8. denygen.py:53-65      generated entries are Read(...) rules, forward-slashed, unique (passes)
 9. denygen.py:94-99      a duplicate pattern in one call is added once (passes)
10. denygen.py:77-82      a UTF-8 BOM settings file merges and keeps every other key (passes)
11. denygen.py:79-93      empty, wrong-shaped, UTF-16 or undecodable settings are refused, bytes unchanged (passes)
12. denygen.py:100-102    a failed settings write is reported as added (STRICT XFAIL)
13. hookrules.py:17-31    the rule texts are single non-empty lines (passes)

Seams: guard_hook.sys is replaced by a SimpleNamespace, re.search is wrapped where the
probe must prove it was not called, os.replace is replaced for the failed-write probe.
Every path is under tmp_path.
"""

import io
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from claude_sessions import denygen, guard_hook, hookrules


@pytest.fixture
def guard(monkeypatch):
    streams = SimpleNamespace(argv=['guard', 'command', 'rm -rf'],
                              stdin=io.StringIO(''), stdout=io.StringIO(),
                              stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', streams)
    return guard_hook


def block(guard, stdin, pattern='rm -rf', field='command'):
    guard.sys.argv = ['guard', field, pattern]
    guard.sys.stdin = stdin
    return guard.main()


def command_payload(command):
    return io.StringIO(json.dumps({'tool_input': {'command': command}}))


def test_empty_or_non_json_stdin_allows_without_searching(guard, monkeypatch):
    search = Mock(side_effect=AssertionError('must not search'))
    monkeypatch.setattr(guard.re, 'search', search)
    for text in ('', '   ', 'not json', '{"tool_input":'):
        assert block(guard, io.StringIO(text)) == 0
    search.assert_not_called()
    assert guard.sys.stderr.getvalue() == ''


@pytest.mark.parametrize('text', ['[]', '["rm -rf"]', 'null', '"rm -rf"', '42', 'true'])
def test_non_object_payload_allows(guard, text):
    assert block(guard, io.StringIO(text)) == 0
    assert guard.sys.stderr.getvalue() == ''


def test_non_string_command_is_searched_as_its_text(guard):
    assert block(guard, io.StringIO(json.dumps({'tool_input': {'command': ['rm -rf', 'x']}}))) == 2
    assert guard.sys.stderr.getvalue() == 'archeus: blocked by archeus\n'
    assert block(guard, io.StringIO(json.dumps({'tool_input': {'command': 123}}))) == 0


LITERAL_CASES = [
    ('rm -rf', 'RM -RF /', 0),
    ('rm -rf', 'rm  -rf /', 0),
    ('rm -rf', 'r""m -rf /', 0),
    ('secrets/', 'secrets\\key', 0),
    ('^/etc/', '/tmp/../etc/passwd', 0),
    ('^/home/', '~/.ssh/id_rsa', 0),
    ('^/home/', '$HOME/.ssh/id_rsa', 0),
    ('rm -rf', 'echo ok; rm -rf x', 2),
    ('rm -rf', 'ls && rm -rf x', 2),
    ('rm -rf', 'ls | rm -rf x', 2),
    ('rm -rf', 'ls\nrm -rf x', 2),
    ('^rm -rf', 'ls\nrm -rf x', 0),
    ('(?i)rm -rf', 'RM -RF /', 2),
]


@pytest.mark.parametrize('pattern, command, code', LITERAL_CASES)
def test_matcher_is_the_literal_regex(guard, pattern, command, code):
    assert block(guard, command_payload(command), pattern) == code


def test_utf8_stdin_with_non_ascii_path_is_matched(guard):
    raw = json.dumps({'tool_input': {'command': 'cat /tmp/ā'}}, ensure_ascii=False)
    stdin = io.TextIOWrapper(io.BytesIO(raw.encode('utf-8')), encoding='utf-8')
    assert block(guard, stdin, '/tmp/ā') == 2


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="guard_hook.py:34 json.load rejects a leading UTF-8 BOM, "
                          "so :35 returns 0 and a blocked command is allowed")
def test_bom_prefixed_stdin_still_blocks(guard):
    text = '﻿' + json.dumps({'tool_input': {'command': 'rm -rf /'}})
    assert block(guard, io.StringIO(text)) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="guard_hook.py:34 json.load reads stdin in the locale codepage "
                          "(cp1252 on Windows, surrogateescape) and guard_hook never "
                          "reconfigures stdin to UTF-8, so a non-ASCII path misses its rule")
def test_stdin_non_ascii_path_is_matched_under_locale_codepage(guard):
    raw = json.dumps({'tool_input': {'command': 'cat /tmp/ā'}}, ensure_ascii=False)
    stdin = io.TextIOWrapper(io.BytesIO(raw.encode('utf-8')), encoding='cp1252',
                             errors='surrogateescape')
    assert block(guard, stdin, '/tmp/ā') == 2


def _project(tmp_path):
    proj = tmp_path / 'proj'
    (proj / 'a' / 'b' / 'dist').mkdir(parents=True)
    (proj / 'node_modules' / 'lib').mkdir(parents=True)
    (proj / '.git' / 'node_modules').mkdir(parents=True)
    (proj / 'sub').mkdir()
    (proj / 'sub' / 'yarn.lock').write_text('y', encoding='utf-8')
    (proj / 'yarn.lock').write_text('y', encoding='utf-8')
    (proj / 'package-lock.json').write_text('{}', encoding='utf-8')
    return str(proj)


def test_scan_heavy_entries_are_well_formed_and_unique(tmp_path):
    pats = [p for p, _ in denygen.scan_heavy(_project(tmp_path))]

    assert pats == sorted(set(pats))
    assert {'Read(a/b/dist/**)', 'Read(node_modules/**)',
            'Read(**/yarn.lock)', 'Read(**/package-lock.json)'} <= set(pats)
    for p in pats:
        assert p.startswith('Read(') and p.endswith(')')
        assert '\\' not in p and not p.startswith('Read(/')
    assert not any('.git' in p for p in pats)


def test_merge_deny_duplicate_input_is_added_once(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()

    added, _existed = denygen.merge_deny(str(proj), ['Read(a/**)', 'Read(a/**)'])

    assert added == 1
    sp = proj / '.claude' / 'settings.json'
    assert json.loads(sp.read_text(encoding='utf-8'))['permissions']['deny'] == ['Read(a/**)']


def test_merge_deny_merges_into_bom_settings_and_keeps_keys(tmp_path):
    proj = tmp_path / 'proj'
    sp = proj / '.claude' / 'settings.json'
    sp.parent.mkdir(parents=True)
    body = {'permissions': {'allow': ['Bash(git:*)']}, 'outputStyle': 'x'}
    sp.write_bytes(b'\xef\xbb\xbf' + json.dumps(body).encode('utf-8'))

    assert denygen.merge_deny(str(proj), ['Read(node_modules/**)']) == (1, 0)

    assert json.loads(sp.read_text(encoding='utf-8')) == {
        'permissions': {'allow': ['Bash(git:*)'], 'deny': ['Read(node_modules/**)']},
        'outputStyle': 'x'}


REFUSED = [
    (b'', 'empty'),
    (b'[]', 'top-level-list'),
    (b'{"permissions": []}', 'permissions-list'),
    (b'{"permissions": {"deny": null}}', 'deny-null'),
    (b'{"permissions": {"deny": "Read(.env)"}}', 'deny-string'),
    ('{"permissions":{"deny":[]}}'.encode('utf-16'), 'utf16-bom'),
    (b'{"permissions": {"deny": ["\xff"]}}', 'bad-utf8'),
]


@pytest.mark.parametrize('raw, _label', REFUSED, ids=[label for _, label in REFUSED])
def test_merge_deny_refuses_unusable_settings_and_keeps_bytes(tmp_path, raw, _label):
    proj = tmp_path / 'proj'
    sp = proj / '.claude' / 'settings.json'
    sp.parent.mkdir(parents=True)
    sp.write_bytes(raw)

    assert denygen.merge_deny(str(proj), ['Read(node_modules/**)']) is None
    assert sp.read_bytes() == raw


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="denygen.py:100-102 merge_deny ignores write_json_atomic's False "
                          "(config.write_atomic returns False on OSError) and returns "
                          "(added, existed) as if the settings file was written")
def test_failed_settings_write_is_not_reported_as_added(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    sp = proj / '.claude' / 'settings.json'
    sp.parent.mkdir(parents=True)
    sp.write_text('{"permissions": {"allow": []}}', encoding='utf-8')
    before = sp.read_bytes()

    def refuse_replace(src, dst):
        raise OSError('synthetic write failure')

    monkeypatch.setattr(os, 'replace', refuse_replace)
    result = denygen.merge_deny(str(proj), ['Read(node_modules/**)'])

    assert sp.read_bytes() == before
    assert result is None or result[0] == 0


def test_rule_texts_are_single_non_empty_lines():
    for text in (hookrules.MINIMAL_CODE, hookrules.CONCISE):
        assert isinstance(text, str)
        assert text and text.strip() == text and '\n' not in text
