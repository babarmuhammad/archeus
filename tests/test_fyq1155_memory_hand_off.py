import os

import pytest

from harness import Sandbox
from claude_sessions import context_inject as ci
from claude_sessions import memrules, transcript


def test_hand_off_keeps_only_the_newest_characters_with_a_cut_marker(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, folder, sids = sb.add_project('beta', n_sessions=1, title='Big')
    msgs = [{'role': 'user', 'text': 'OLDEST ' + 'a' * 1_500_000},
            {'role': 'assistant', 'text': 'NEWEST ' + 'b' * 1_500_000}]
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p: iter(msgs))
    ctx_path, _title = ci._write_context_file(actual, folder, sids[0], 'default')
    text = open(ctx_path, encoding='utf-8').read()
    assert len(text) < 70_000
    assert 'OLDEST' not in text
    assert 'NEWEST' not in text
    assert text.endswith('b' * 100 + '\n\n')
    assert '1 earlier messages and the first' in text


def test_small_transcript_is_handed_over_whole_without_a_marker(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, folder, sids = sb.add_project('gamma', n_sessions=1, title='Small')
    msgs = [{'role': 'user', 'text': 'FIRST'}, {'role': 'assistant', 'text': 'LAST'}]
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p: iter(msgs))
    ctx_path, _title = ci._write_context_file(actual, folder, sids[0], 'default')
    text = open(ctx_path, encoding='utf-8').read()
    assert 'FIRST' in text and 'LAST' in text
    assert 'left out' not in text


@pytest.mark.xfail(strict=True, reason='OWNER fyq1155 N2: enabled prune deletes unmarked archeus-mem-* (pins in test_gaps12, test_memrules, test_memauto, test_gaps21)')
def test_enabled_prune_keeps_a_user_rule_named_with_the_archeus_prefix(monkeypatch, tmp_path):
    from claude_sessions import config
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_rules': True})
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    user = rules / (memrules.RULE_PREFIX + 'mine.md')
    user.write_text('# my own rule\n', encoding='utf-8')
    memrules.sync_rules(str(tmp_path), None, {'entities': [], 'relations': [], 'summaries': {}})
    assert user.read_text(encoding='utf-8') == '# my own rule\n'
