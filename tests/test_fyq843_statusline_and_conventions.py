"""fyq843: two small log and path fixes.
T-2390 review 8: a bare interpreter name (no directory) must not make the windowless
lookup test the current working directory; it returns the name unchanged.
T-2389 review F8: the CLAUDE.md read warning must not carry the account-home path."""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, conventions, statusline


def test_a_bare_interpreter_name_is_not_looked_up_in_the_working_directory(tmp_path, monkeypatch):
    (tmp_path / 'pythonw.exe').write_text('x', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(statusline.os, 'name', 'nt')
    monkeypatch.setattr(sys, 'executable', 'python.exe')
    assert statusline._interpreter() == 'python.exe'


def test_an_unreadable_claude_md_warning_omits_the_path(tmp_path, monkeypatch, caplog):
    path = tmp_path / 'CLAUDE.md'
    path.write_text('mine\n', encoding='utf-8')
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(path))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(conventions, 'build_block', lambda: 'block')

    def denied(*a, **kw):
        raise PermissionError(13, 'denied', str(path))

    monkeypatch.setattr(conventions, 'open', denied, raising=False)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert conventions.sync_to_global(str(tmp_path)) is False
    text = ' '.join(r.getMessage() for r in caplog.records)
    assert 'cannot be read' in text
    assert str(tmp_path) not in text
    assert str(tmp_path).replace('\\', '\\\\') not in text   # repr of a Windows path doubles the backslashes
