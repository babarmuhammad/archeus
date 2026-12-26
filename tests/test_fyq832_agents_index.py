import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import agents


def test_failed_index_write_removes_the_stale_index(monkeypatch, tmp_path):
    proj = tmp_path / 'proj'
    dest = proj / '.claude' / 'agents'
    dest.mkdir(parents=True)
    (dest / 'a.md').write_text('---\nname: a\ndescription: Use when x.\n---\nBody\n', encoding='utf-8')
    idx = proj / '.claude' / agents.AGENT_INDEX
    idx.write_text('{"agents": [{"name": "gone", "keywords": []}]}', encoding='utf-8')
    monkeypatch.setattr(agents._c, 'write_atomic', lambda *a, **k: False)
    assert agents.write_agent_index(str(proj)) == 0
    assert not idx.exists()
