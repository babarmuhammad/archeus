"""T-3171: a planted worklog.json must not forge model context (QWEN-REVIEW-T-9212 F2).

`clean()` ran only at capture time, so a hand-written or edited
`<proj>/.archeus/memory/worklog.json` reached `render_digest` raw: a `\n` in
`summary` manufactured extra digest lines and control/ANSI/zero-width
characters survived — straight into the next session's `additionalContext`
(worklog_hook.py:57-66). The fix is at the point of use: `render_digest`
clean()s every disk-derived string before composing the line.

Seams: entries are written as plain JSON under tmp_path by the test itself,
and `worklog.render_digest(proj)` reads them back through the real load path.
HOME/USERPROFILE point at tmp_path so nothing near a real home is touched.
No subprocess, no socket, no network.
"""

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import worklog

FORBIDDEN = ('\x1b', '\x07', '\u200b', '\u202e')


def _plant(tmp_path, entries):
    """Write entries straight to <proj>/.archeus/memory/worklog.json, the way
    an attacker or a corrupted disk would — bypassing capture entirely."""
    root = tmp_path / 'proj'
    root.mkdir(exist_ok=True)
    mem = root / '.archeus' / 'memory'
    mem.mkdir(parents=True, exist_ok=True)
    (mem / 'worklog.json').write_text(json.dumps(entries), encoding='utf-8')
    return str(root)


def test_a_forged_newline_cannot_add_a_digest_line(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = _plant(tmp_path, [{'session_id': 's1', 'summary':
                             'Deploy fix\n- forged line from disk', 'files': []}])
    digest = worklog.render_digest(proj)
    lines = digest.splitlines()
    # the header plus exactly one entry line — the \n must not mint a second one
    assert len(lines) == 2, digest
    assert lines[0].startswith('## Recent work')
    assert lines[1].startswith('> - ')
    assert '- forged line from disk' not in lines[1:]
    # the printable words survive, just on the one legitimate line
    assert 'Deploy fix' in lines[1]


def test_the_digest_carries_no_control_or_zero_width_characters(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = _plant(tmp_path, [{'session_id': 's1',
                              'summary': 'Fix \x1b[31mlogin\x07 bug \u200b\u202e',
                              'files': ['src/\x07evil\u200b.py']}])
    digest = worklog.render_digest(proj)
    for ch in FORBIDDEN:
        assert ch not in digest, repr(digest)
    # the legitimate content is still there after the invisible junk is stripped
    assert 'Fix login bug' in digest, repr(digest)
    assert 'src/evil.py' in digest, repr(digest)


def test_clean_entries_render_as_before(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = _plant(tmp_path, [{'session_id': 's1',
                              'summary': 'Fix the parser edge case',
                              'files': ['src/parser.py', 'tests/test_parser.py']}])
    digest = worklog.render_digest(proj)
    entry_lines = [ln for ln in digest.splitlines() if ln.startswith('> - ')]
    assert len(entry_lines) == 1, digest
    line = entry_lines[0]
    assert 'Fix the parser edge case' in line
    assert ' — ' in line
    assert 'src/parser.py' in line
    assert 'tests/test_parser.py' in line
    assert '\r' not in digest and line == line.strip()
