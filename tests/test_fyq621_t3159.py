from claude_sessions import worktrees


def test_changed_files_split_on_newlines_only(monkeypatch):
    out = 'src/a b.py\nsrc/c\x0bd.py\nplain.txt\n'
    monkeypatch.setattr(worktrees, '_git', lambda args, path: out)
    assert worktrees._changed_files('/wt', 'a' * 40, []) == {
        'src/a b.py', 'src/c\x0bd.py', 'plain.txt'}
