"""fyq417 delta28 rows: each test fails on the defect its row names.

Junctions stand in for links (symlinks need privilege on this host); the link test patches
os.path.islink so the junction is walked the way a POSIX symlink is. Nothing outside tmp_path
is written and no process is started.
"""

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from archeus.core.execution import canonical as C  # noqa: E402
from test_fyq385_rows import _MD, _result, _scaffold  # noqa: E402


def _junction(link, target):
    import subprocess
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen_ui = _load('gen_ui')


# ── 1 canonical._glob_outside: a directory link inside the workspace is held, not walked past

@pytest.mark.skipif(os.name != 'nt', reason='junction')
def test_glob_through_an_inside_directory_link_is_held_not_read_as_inside(monkeypatch, tmp_path):
    ws = tmp_path / 'ws'
    (ws / 'src').mkdir(parents=True)
    (ws / 'data').mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.txt').write_text('x', encoding='utf-8')
    _junction(ws / 'src' / 'alias', ws / 'data')
    _junction(ws / 'data' / 'escape', outside)
    real_islink = os.path.islink
    monkeypatch.setattr(C, '_is_junction', lambda p: False)
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: real_islink(p) or os.path.basename(p) in ('alias', 'escape'))
    _actions, unclassified = C.canonicalise(
        'Glob', {'path': 'src', 'pattern': '*/escape/*.txt'}, {'workdir': str(ws)})
    assert unclassified


# ── 2 claude_md: a killed child with partial Markdown and no successful result falls back

def test_killed_child_with_partial_markdown_and_no_result_falls_back(monkeypatch, tmp_path, capsys):
    partial = {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': _MD}]}}
    cm, project, made = _scaffold(monkeypatch, tmp_path, [json.dumps(partial) + '\n'], linger=True)
    cm.ai_scaffold_claude_md(str(project), None)
    assert made[0].killed
    assert 'FYQ385-MARK' not in (project / 'CLAUDE.md').read_text(encoding='utf-8')
    assert 'AI analysis failed' in capsys.readouterr().out


def test_killed_child_after_a_successful_result_is_still_kept(monkeypatch, tmp_path):
    cm, project, made = _scaffold(monkeypatch, tmp_path, [_result(_MD)], linger=True)
    cm.ai_scaffold_claude_md(str(project), None)
    assert made[0].killed
    assert 'FYQ385-MARK' in (project / 'CLAUDE.md').read_text(encoding='utf-8')


# ── 3 gen_ui: a chmod failure after mkstemp closes the descriptor and leaves no staged file

def test_gen_ui_a_chmod_failure_closes_the_staged_descriptor(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    target = tmp_path / 'out' / 'ui.js'
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(target): 'body\n'}, []))
    fds = []
    real_mkstemp = tempfile.mkstemp
    real_close = os.close

    def recording_mkstemp(*a, **k):
        fd, name = real_mkstemp(*a, **k)
        fds.append(fd)
        return fd, name

    def failing_chmod(path, mode):
        raise OSError('chmod refused')

    monkeypatch.setattr(gen_ui.tempfile, 'mkstemp', recording_mkstemp)
    monkeypatch.setattr(gen_ui.os, 'chmod', failing_chmod)
    closed = []
    monkeypatch.setattr(gen_ui.os, 'close', lambda fd: (closed.append(fd), real_close(fd)))
    assert gen_ui.main([]) == 1
    assert fds and fds[0] in closed
    assert not [p for p in (tmp_path / 'out').iterdir() if p.name.endswith('.tmp')]
