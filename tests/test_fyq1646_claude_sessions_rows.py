"""fyq1646: claude_md / agents / outputstyles rows of the Qwen triage T-2798..T-2809."""
import os

from claude_sessions import agents, claude_md, outputstyles


# ── T-2797 F3: the exclude write runs after the per-path lock is released ──

def test_new_claude_md_exclude_runs_after_the_path_lock_is_released(tmp_path, monkeypatch):
    lock = claude_md._path_lock(str(tmp_path / 'CLAUDE.md'))
    seen = []
    monkeypatch.setattr(claude_md._c, 'exclude_from_git',
                        lambda project, names: seen.append(lock.locked()))
    ok, _old, _new = claude_md.upsert_block(str(tmp_path), '<!-- S -->', '<!-- E -->',
                                            '<!-- S -->\nx\n<!-- E -->\n')
    assert ok is True
    assert seen == [False]


# ── T-2804 F4: a .bak written before a failed CLAUDE.md write is still excluded ──

def test_bak_is_excluded_when_the_claude_md_write_fails_after_the_bak(tmp_path, monkeypatch):
    md = tmp_path / 'CLAUDE.md'
    md.write_bytes(b'old\n')
    real_write = claude_md._cfg.write_atomic

    def write_atomic(path, text):
        return real_write(path, text) if path.endswith('.bak') else False
    calls = []
    monkeypatch.setattr(claude_md._cfg, 'write_atomic', write_atomic)
    monkeypatch.setattr(claude_md._cfg, 'exclude_created',
                        lambda project, path, existed: calls.append((path, existed)))
    assert claude_md.write_claude_md(str(md), 'old\n', '# new\n', str(tmp_path), None, 'test') is False
    assert calls[0] == (str(md) + '.bak', False)


# ── T-2803 F9: a failing exclude does not escape write_agent ──

def test_write_agent_keeps_ok_when_the_exclude_raises(tmp_path, monkeypatch):
    # T-2816 F8: the file is written before the git-ignore, so its failure is not the write's
    def boom(*_a):
        raise OSError('git unavailable')
    monkeypatch.setattr(agents._c, 'exclude_created', boom)
    path = os.path.join(str(tmp_path), '.claude', 'agents', 'a.md')
    assert agents.write_agent(path, {'name': 'a', 'description': 'd'}, 'body',
                              project_path=str(tmp_path)) is True
    assert os.path.isfile(path)


# ── T-2803 F10: a dangling link at the agent path is a new file, so it is excluded ──

def test_write_agent_raw_treats_a_dangling_link_at_the_path_as_new(tmp_path, monkeypatch):
    real_lexists, real_exists = os.path.lexists, os.path.exists

    def is_agent(p):
        return os.path.basename(str(p)) == 'a.md'
    monkeypatch.setattr(os.path, 'lexists', lambda p: True if is_agent(p) else real_lexists(p))
    monkeypatch.setattr(os.path, 'exists', lambda p: False if is_agent(p) else real_exists(p))
    monkeypatch.setattr(agents._c, 'write_atomic', lambda path, text: True)
    seen = []
    monkeypatch.setattr(agents._c, 'exclude_created',
                        lambda project, path, existed: seen.append(existed))
    out = agents.write_agent_raw('---\nname: a\n---\nbody', 'a', scope='project',
                                 project_path=str(tmp_path))
    assert out['ok'] is True
    assert seen == [False]


# ── Q365: a symlinked output-style file is a read-only stub, never read through ──

def _link_style(tmp_path, monkeypatch):
    d = tmp_path / 'output-styles'
    d.mkdir()
    f = d / 'link.md'
    f.write_text('---\nname: link\n---\nbody through the link\n', encoding='utf-8')
    real_islink = os.path.islink
    target = os.path.normcase(str(f))
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: os.path.normcase(str(p)) == target or real_islink(p))
    return f


def test_symlinked_style_is_listed_as_a_read_only_stub(tmp_path, monkeypatch):
    _link_style(tmp_path, monkeypatch)
    rows = [s for _scope, s in outputstyles._custom(cfgdir=str(tmp_path))]
    assert len(rows) == 1
    assert rows[0]['link'] is True and rows[0]['unreadable'] is True
    assert outputstyles.read('link', cfgdir=str(tmp_path)) == ''


def test_delete_of_a_symlinked_style_unlinks_it_only(tmp_path, monkeypatch):
    f = _link_style(tmp_path, monkeypatch)
    target = tmp_path / 'elsewhere.md'
    target.write_text('the real file', encoding='utf-8')
    removed = []
    real_remove = os.remove
    monkeypatch.setattr(outputstyles.os, 'remove', lambda p: (removed.append(str(p)), real_remove(p)))
    ok, _msg = outputstyles.delete('link', cfgdir=str(tmp_path))
    assert ok is True
    assert removed == [str(f)]
    assert target.read_text(encoding='utf-8') == 'the real file'


def test_save_names_a_symlinked_style_as_a_link(tmp_path, monkeypatch):
    f = _link_style(tmp_path, monkeypatch)
    before = f.read_text(encoding='utf-8')
    ok, msg = outputstyles.save('link', 'd', 'new body', cfgdir=str(tmp_path))
    assert ok is False
    assert 'is a link' in msg
    assert f.read_text(encoding='utf-8') == before
