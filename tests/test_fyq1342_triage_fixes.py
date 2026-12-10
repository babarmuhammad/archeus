"""pv20-fyq1342 (P24 fix): mask_detail masks an inline Environment or Headers value under
any colon spacing and keeps its block armed; the TUI detail pager applies redact();
a non-Latin token after a key break is guarded like a Latin one; a snapshot restore
writes the bytes back unchanged; POSIX editor launch waits (OWNER pin)."""

import os
import subprocess
from types import SimpleNamespace

import pytest

from archeus.core.redact import redact
from claude_sessions import config, diffview, mcp


@pytest.mark.parametrize('line', [
    'Environment: \n    API_KEY=zzt1\n',
    'Environment:TOKEN=zzt2\n',
    'Environment:\tTOKEN=zzt3\n',
    'Environment: TOKEN=zzt4\n',
    'Headers: Authorization: Bearer zzt5\n',
])
def test_inline_label_under_any_spacing_masks_its_value(line):
    out = mcp.mask_detail(line)
    assert 'zzt' not in out


def test_inline_value_keeps_the_block_armed_for_its_continuation_lines():
    out = mcp.mask_detail('Environment: A=1\n    B=zzt6\n')
    assert 'zzt6' not in out
    assert 'Environment: A=[redacted]' in out.splitlines()


def test_tui_detail_pager_redacts_url_userinfo_and_args(monkeypatch):
    shown = []
    monkeypatch.setattr(mcp, '_mcp_run', lambda args, label, **kw: (
        'URL: https://user:zzpw9@example.com/mcp\nArgs: --token=zzargs9\n', False))
    monkeypatch.setattr(mcp, 'pager', lambda crumbs, lines, **kw: shown.extend(lines))
    mcp._mcp_detail('srv')
    text = '\n'.join(shown)
    assert 'zzpw9' not in text
    assert 'zzargs9' not in text


def test_cyrillic_key_line_after_a_break_is_prose_like_latin():
    text = 'token:\nЗначение: это текст\n'
    assert redact(text) == text


def test_cyrillic_key_after_a_break_is_not_taken_as_the_value():
    text = 'password=\nпароль=xyz\n'
    assert redact(text) == text


def test_cyrillic_value_after_a_break_is_still_masked():
    text = 'password=\nпароль123abc\n'
    assert 'пароль123abc' not in redact(text)


def test_restore_writes_non_utf8_snapshot_bytes_back_unchanged(tmp_path):
    proj = str(tmp_path)
    old_b = b'a\xff\xfeb\nline\n'
    new_b = b'new text\n'
    with open(os.path.join(proj, 'CLAUDE.md'), 'wb') as f:
        f.write(new_b)
    diffview.record(proj, '', 'claude_md', old_b.decode('utf-8', 'surrogateescape'),
                    new_b.decode('utf-8', 'surrogateescape'))
    ts = diffview.versions(proj, '', 'claude_md')[0]['ts']
    ok, _ = diffview.restore(proj, '', 'claude_md', ts)
    assert ok
    with open(os.path.join(proj, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == old_b
    snap = os.path.join(diffview._candidate_dirs(proj, '')[0], 'claude_md.prev')
    with open(snap, 'rb') as f:
        assert f.read() == new_b


@pytest.mark.real_editor
@pytest.mark.xfail(strict=True, reason='OWNER: POSIX _spawn_editor discards the Popen and '
                   'shares the TUI stdio; waiting for the editor changes the TUI flow')
def test_posix_editor_is_waited_for(monkeypatch):
    events = []

    class FakePopen:
        def __init__(self, args, **kw):
            events.append('spawn')

        def wait(self, *a, **kw):
            events.append('wait')

    monkeypatch.setattr(subprocess, 'Popen', FakePopen)
    monkeypatch.setattr(config, 'os', SimpleNamespace(name='posix'))
    assert config._spawn_editor('/usr/bin/vim', '/tmp/x.md') is True
    assert events == ['spawn', 'wait']
