from claude_sessions import denygen, render, ui


def test_deny_screen_shows_scanned_names_as_inert_text(monkeypatch, tmp_path):
    evil = '\x1b]0;PWNED\x07'
    monkeypatch.setattr(denygen, 'scan_heavy', lambda p: [('Read(x%s/**)' % evil, 'why' + evil)])
    frames = []
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    denygen.deny_rules_screen(str(tmp_path), 'name')
    assert '\x1b]0;PWNED' not in '\n'.join(frames[-1])
