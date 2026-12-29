from claude_sessions import checkpoints


def _diff(monkeypatch, old, new):
    vals = {1: old, 2: new}
    monkeypatch.setattr(checkpoints, 'read_version',
                        lambda sid, path, v, cfgdir=None, limit=None: vals[v])
    return checkpoints.diff_versions('s', 'file.txt', 1, 2)


def test_last_line_without_newline_is_not_welded_to_the_next_line(monkeypatch):
    out = _diff(monkeypatch, 'a', 'a\nb\n')
    lines = out.split('\n')
    assert '-a' in lines
    assert not any(l.startswith('-a+') for l in lines)
    assert '+b' in lines
