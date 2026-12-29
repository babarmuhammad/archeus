import builtins
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox
from claude_sessions import agents


def _seed(sb, name):
    d = sb.agents_lib / '01-core'
    d.mkdir(parents=True, exist_ok=True)
    agents.write_agent(str(d / f'{name}.md'),
                       {'name': name, 'description': 'Use when x.'}, 'Body %s.' % name)


def test_flush_failure_on_a_new_agent_file_leaves_no_partial_file(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = tmp_path / 'proj'
    proj.mkdir()
    real_open = builtins.open

    class FailOnClose:
        def __init__(self, f):
            self._f = f

        def write(self, s):
            return self._f.write(s)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()          # the bytes reach the disk, then the flush is refused
            raise OSError('simulated disk full')

    def fake_open(path, mode='r', *a, **k):
        f = real_open(path, mode, *a, **k)
        if 'x' in mode and str(path).endswith('a.md'):
            return FailOnClose(f)
        return f

    monkeypatch.setattr(agents, 'open', fake_open, raising=False)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 0
    assert not (proj / '.claude' / 'agents' / 'a.md').exists()
    manifest = proj / '.claude' / 'agents' / agents._MANIFEST
    assert not manifest.is_file() or 'a.md' not in json.loads(
        manifest.read_text(encoding='utf-8')).__repr__()
