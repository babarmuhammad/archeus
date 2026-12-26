import os
import sys

from claude_sessions import statusline


def test_a_bare_interpreter_name_is_not_resolved_against_the_working_directory(tmp_path, monkeypatch):
    (tmp_path / 'pythonw.exe').write_text('x', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(statusline.os, 'name', 'nt')
    monkeypatch.setattr(sys, 'executable', 'python')
    assert statusline._interpreter() == 'python'
    assert os.path.basename(statusline._interpreter()) != 'pythonw.exe'
