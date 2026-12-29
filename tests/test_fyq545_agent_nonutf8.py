import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import Sandbox
from claude_sessions import agents


def _lib_file(sb, raw):
    d = sb.agents_lib / '01-core'
    d.mkdir(parents=True, exist_ok=True)
    p = d / 'nb.md'
    p.write_bytes(raw)
    return p


def test_managed_agent_update_keeps_non_utf8_bytes(monkeypatch, tmp_path):
    """A library agent holding a non-UTF-8 byte (0x80) must update byte for byte.
    The source is read with surrogateescape; the managed rewrite used to encode
    strictly, fail silently, and leave the stale copy in place."""
    sb = Sandbox(monkeypatch, tmp_path)
    src = _lib_file(sb, b'---\nname: nb\ndescription: Use when x.\n---\nBody \x80 OLD.\n')
    proj = tmp_path / 'proj'
    proj.mkdir()
    dest = proj / '.claude' / 'agents' / 'nb.md'

    assert agents.sync_project_agents(str(proj), ['01-core/nb'], routed=False) == 1
    assert b'Body \x80 OLD.' in dest.read_bytes()

    src.write_bytes(b'---\nname: nb\ndescription: Use when x.\n---\nBody \x80 NEW \xff.\n')
    assert agents.sync_project_agents(str(proj), ['01-core/nb'], routed=False) == 1
    assert b'Body \x80 NEW \xff.' in dest.read_bytes()
    assert b'OLD' not in dest.read_bytes()
