"""fyq1035 (T-3272): an exec-capable first word is refused whatever its letter case.

Windows writes runners in any case (`python.EXE`, `Node`); the allowlist must still refuse them.
"""

import json

import pytest

from claude_sessions import config as cfg
from claude_sessions import diffview, health


@pytest.mark.parametrize('word', ['python.EXE', 'Node', 'NPX.CMD', 'Pip3.Bat'])
def test_allowlist_refuses_exec_word_in_any_case(tmp_path, monkeypatch, word):
    monkeypatch.setattr(health, 'frequent_bash_commands',
                        lambda folder: [(word, 3), ('ls', 3)])
    seen = {}
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: seen.update(new=new) or True)
    monkeypatch.setattr(cfg, 'write_atomic', lambda p, text: True)
    health.propose_allowlist(str(tmp_path), str(tmp_path))
    assert json.loads(seen['new'])['permissions']['allow'] == ['Bash(ls:*)']
