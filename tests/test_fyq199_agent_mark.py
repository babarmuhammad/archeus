"""fyq199 guards for owner answers Q224 and Q264: archeus marks every agent file it
places, and sync removes or overwrites only marked files. The strict probes for the
forged-manifest case live in test_r52_t2224_a.py and test_r52_hunt_d.py.

Everything runs in tmp_path; the library lookup is stubbed, and no account home is read.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from claude_sessions import agents  # noqa: E402

AGENT = '---\nname: rev\ndescription: Use when reviewing.\n---\n\nBody\n'


def _library_file(tmp_path):
    src = tmp_path / 'lib' / '01-core' / 'rev.md'
    src.parent.mkdir(parents=True)
    src.write_text(AGENT, encoding='utf-8')
    return src


def test_sync_removes_a_raw_library_copy_when_deselected(monkeypatch, tmp_path):
    src = _library_file(tmp_path)
    monkeypatch.setattr(agents, 'find_library_agent', lambda ref: str(src) if ref == 'rev' else None)
    proj = tmp_path / 'proj'
    proj.mkdir()
    dest = proj / '.claude' / 'agents' / 'rev.md'

    assert agents.sync_project_agents(str(proj), ['rev'], routed=False) == 1
    assert agents._ours(str(dest))

    assert agents.sync_project_agents(str(proj), [], routed=False) == 0
    assert not dest.exists()


def test_generated_agent_keeps_its_category_and_gets_a_mark(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()

    r = agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(proj),
                               category='Reviewers')

    assert r['ok'], r
    meta, body = agents.parse_agent(r['path'])
    assert meta['name'] == 'rev'
    assert meta['category'] == 'Reviewers'
    assert meta[agents._KEY] == agents._mark('rev.md')
    assert body.endswith('Body\n')
    assert agents._ours(r['path'])


def test_a_user_file_quoting_the_mark_in_its_body_is_not_ours(tmp_path):
    proj = tmp_path / 'proj'
    d = proj / '.claude' / 'agents'
    d.mkdir(parents=True)
    mine = d / 'mine.md'
    mine.write_text(AGENT + f"\nnote: {agents._KEY}: {agents._mark('mine.md')}\n", encoding='utf-8')

    assert not agents._ours(str(mine))
