from claude_sessions import loops


def test_run_once_redacts_failure_text_before_it_is_stored(monkeypatch, tmp_path):
    cfg = str(tmp_path / 'cfg')
    loops._save([{'id': 'L1', 'kind': 'session', 'cfgdir': cfg, 'prompt': 'x',
                  'perm': 'acceptEdits', 'name': 'n'}], cfg)
    secret = 'sk-ant-api03-' + 'A' * 40
    monkeypatch.setattr(loops, '_run_claude',
                        lambda row: ('', 'Authorization: Bearer ' + secret, 1))
    monkeypatch.setattr(loops, 'write_journal_block', lambda row: None)
    monkeypatch.setattr(loops, 'unschedule', lambda loop_id: None)
    loops.run_once('L1', cfg)
    saved = loops._load(cfg)[0]
    assert secret not in saved['last_error']
    assert secret not in saved['journal'][0]['text']
