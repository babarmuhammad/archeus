"""Card fyq880: state files written through the atomic helper, fsynced before the rename."""
import os

import pytest

from claude_sessions import main, sessions, status_hook


def test_save_name_keeps_old_name_when_replace_fails(tmp_path, monkeypatch):
    (tmp_path / 'abc.name').write_text('Old', encoding='utf-8')

    def refuse(src, dst):
        raise OSError(28, 'disk full')
    monkeypatch.setattr(os, 'replace', refuse)
    with pytest.raises(OSError):
        sessions.save_name(str(tmp_path), 'abc', 'New')
    assert (tmp_path / 'abc.name').read_text(encoding='utf-8') == 'Old'


def test_choice_write_fsyncs_before_replace(monkeypatch, tmp_path):
    target = tmp_path / 'choice_claude.txt'
    monkeypatch.setattr(main, 'choice_file', str(target))
    events = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, 'fsync', lambda fd: (events.append('fsync'), real_fsync(fd)))
    monkeypatch.setattr(os, 'replace', lambda s, d: (events.append('replace'), real_replace(s, d)))
    main._write_choice_file('v8|a')
    assert events == ['fsync', 'replace']
    assert target.read_bytes() == b'v8|a\r\n'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: status_hook falls back to an in-place write when the replace is refused; '
    'pinned by tests/test_fyq451_rows.py. Recommend write_atomic with a retry budget '
    'and no in-place fallback'))
def test_status_hook_never_writes_state_in_place(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    real_open = open
    in_place = []

    def spy(file, mode='r', *a, **k):
        if str(file).endswith('s1.json') and 'w' in mode:
            in_place.append(str(file))
        return real_open(file, mode, *a, **k)

    def refuse(src, dst):
        raise PermissionError(13, 'the file is in use', dst)
    monkeypatch.setattr(status_hook, 'open', spy, raising=False)
    monkeypatch.setattr(status_hook.os, 'replace', refuse)
    status_hook.handle({'session_id': 's1', 'hook_event_name': 'UserPromptSubmit'})
    assert not in_place
