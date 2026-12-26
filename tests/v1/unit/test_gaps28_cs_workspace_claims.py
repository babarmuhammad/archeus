from __future__ import annotations

import pytest

from claude_sessions import claude_md, mcp, memory, workspace

MEM_TEXT = 'The app ships 32 palettes.'

# no byte of it is valid UTF-8: errors='ignore' decodes it to '', strict read raises
UNDECODABLE = b'\x80\x81\x82\xfe\xff' * 64


def _seams(monkeypatch, md_path):
    monkeypatch.setattr(workspace, '_git_head', lambda p: ('', '', ''))
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(claude_md, 'resolve_memory_files',
                        lambda p: [('project', str(md_path), True, [])])
    monkeypatch.setattr(memory, 'load_memory',
                        lambda p, f: {'entities': [{'summary': MEM_TEXT}]})
    monkeypatch.setattr(mcp, '_mcp_ready', False)


def _gather(tmp_path, monkeypatch, md_bytes):
    project = tmp_path / 'project'
    project.mkdir()
    md = project / 'CLAUDE.md'
    md.write_bytes(md_bytes)
    _seams(monkeypatch, md)
    return workspace._gather_live(str(project), None), md


def test_an_undecodable_claude_md_is_not_compared_and_agrees(tmp_path, monkeypatch):
    live, md = _gather(tmp_path, monkeypatch, UNDECODABLE)
    with pytest.raises(UnicodeDecodeError):
        md.read_text(encoding='utf-8')
    assert md.read_text(encoding='utf-8', errors='ignore') == ''
    assert live['claim_conflicts'] is None


def test_a_readable_claude_md_that_disagrees_is_still_reported(tmp_path, monkeypatch):
    live, _md = _gather(tmp_path, monkeypatch, 'The app ships 29 palettes.'.encode('utf-8'))
    assert live['claim_conflicts'] == [('palettes', 29, 32)]


def test_a_genuinely_empty_claude_md_still_agrees(tmp_path, monkeypatch):
    live, _md = _gather(tmp_path, monkeypatch, b'')
    assert live['claim_conflicts'] == []


def test_the_undecodable_case_earns_no_fresh_credit(tmp_path, monkeypatch):
    live, _md = _gather(tmp_path, monkeypatch, UNDECODABLE)
    checks, _score, _safe = workspace._evaluate(workspace._empty_manifest(), live)
    row = next(c for c in checks if c['name'] == 'claude_md_claims')
    assert row['applicable'] is False
    assert (row['state'], row['detail']) != ('fresh', 'prose agrees with memory')
