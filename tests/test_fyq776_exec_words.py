import json

import pytest

from claude_sessions import config as cfg
from claude_sessions import diffview, health


def _allowed(monkeypatch, tmp_path, word):
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda folder: [(word, 3)])
    seen = {}
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: seen.update(new=new) or True)
    monkeypatch.setattr(cfg, 'write_atomic', lambda p, text: True)
    health.propose_allowlist(str(tmp_path), str(tmp_path))
    return json.loads(seen['new'])['permissions']['allow'] if 'new' in seen else []


@pytest.mark.parametrize('word', [
    'npx', 'pip', 'pip3.11', 'uv', 'poetry', 'bun', 'deno', 'cargo', 'bundle', 'gem',
    'doas', 'fish', 'ksh', 'csh', 'tcsh', 'dash', 'ash',
    'python.exe', 'python3.exe', 'py.exe', 'sh.exe', 'bash.exe', 'node.exe', 'npm.cmd', 'pwsh.exe'])
def test_exec_capable_word_is_never_proposed(monkeypatch, tmp_path, word):
    assert _allowed(monkeypatch, tmp_path, word) == []


def test_an_ordinary_word_is_still_proposed(monkeypatch, tmp_path):
    assert _allowed(monkeypatch, tmp_path, 'ls') == ['Bash(ls:*)']
