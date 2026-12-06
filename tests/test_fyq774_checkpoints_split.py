from claude_sessions import checkpoints


def test_diff_versions_does_not_flag_a_form_feed_line_as_unterminated(monkeypatch):
    texts = {'a': 'a\x0cb\n', 'b': 'a\x0cc\n'}
    monkeypatch.setattr(checkpoints, 'read_version',
                        lambda sid, path, v, cfgdir=None, limit=None: texts[v])
    out = checkpoints.diff_versions('s', 'f.py', 'a', 'b')
    assert '\ No newline' not in out
    assert '-a\x0cb\n' in out and '+a\x0cc\n' in out
