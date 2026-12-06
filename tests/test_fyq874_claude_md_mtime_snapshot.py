"""The conflicts check compares README and CLAUDE.md as they were when the live
facts were gathered: a CLAUDE.md rewritten after _gather_live must not change the
answer, or one status call mixes two moments."""

import os

import pytest

from claude_sessions import workspace


@pytest.mark.xfail(strict=True, reason='OWNER: _evaluate reads CLAUDE.md mtime from disk; the fix (mtime in claude_md_files from _gather_live) changes the claude_md_files contract that test_gaps24_workspace_a.py::test_conflicts_needs_readme_strictly_newer pins. Recommend: owner allows the contract change and that test adds the key')
def test_conflicts_use_the_claude_md_mtime_gathered_with_the_rest(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    proj = tmp_path / 'proj'
    proj.mkdir()
    md, readme = proj / 'CLAUDE.md', proj / 'README.md'
    md.write_text('# notes\n', encoding='utf-8')
    readme.write_text('# readme\n', encoding='utf-8')
    os.utime(md, (1000, 1000))
    os.utime(readme, (2000, 2000))

    live = workspace._gather_live(str(proj), None)
    os.utime(md, (3000, 3000))  # CLAUDE.md edited after the snapshot

    checks, _score, _safe = workspace._evaluate(workspace._empty_manifest(), live)
    got = next(c for c in checks if c['name'] == 'conflicts')
    assert got['state'] == 'stale', got
