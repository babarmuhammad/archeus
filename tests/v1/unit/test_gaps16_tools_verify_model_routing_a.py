"""Round-19 gaps, tools/verify_model_routing.py lines 1-126: model classification,
the transcript parser, the sidechain and main-turn routing rules, the newest
transcript pick and main's exit paths. Transcripts are small JSONL files in
tmp_path; CONFIG_PROJECTS is pointed there, the real ~/.claude is never read.
"""

import json
import os
import sys

import pytest

from tools import verify_model_routing as V


def _jsonl(path, lines):
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def _turn(model, sidechain=False, uuid='u', typ='assistant'):
    msg = {'model': model} if model is not None else None
    obj = {'type': typ, 'message': msg, 'uuid': uuid}
    if sidechain is not None:
        obj['isSidechain'] = sidechain
    return json.dumps(obj)


def _t(model, sidechain=False, uuid='u'):
    return {'model': model, 'sidechain': sidechain, 'uuid': uuid}


def test_sidechain_non_sonnet5_goes_to_agent_violations_and_sonnet5_to_neither():
    res = V.check_routing([_t('claude-opus-4', sidechain=True, uuid='bad'),
                           _t('claude-sonnet-5', sidechain=True, uuid='ok')])
    assert [t['uuid'] for t in res['agent_violations']] == ['bad']
    assert res['main_violations'] == []


def test_main_turn_provider_model_is_fine_and_claude_model_is_a_main_violation():
    res = V.check_routing([_t('deepseek-v3', uuid='fine'), _t('claude-haiku-4', uuid='bad')])
    assert [t['uuid'] for t in res['main_violations']] == ['bad']
    assert res['agent_violations'] == []


def test_none_and_synthetic_models_are_never_reported_or_violations():
    res = V.check_routing([_t(None, sidechain=True), _t('<synthetic>', sidechain=True),
                           _t(None), _t('<synthetic>')])
    assert res == {'main_models': [], 'agent_models': [],
                   'main_violations': [], 'agent_violations': []}


def test_model_lists_are_sorted_deduplicated_and_exclude_unreported():
    res = V.check_routing([_t('zeta-1'), _t('alpha-2'), _t('alpha-2'), _t(None),
                           _t('claude-sonnet-5', sidechain=True),
                           _t('claude-sonnet-5', sidechain=True), _t('<synthetic>', True)])
    assert res['main_models'] == ['alpha-2', 'zeta-1']
    assert res['agent_models'] == ['claude-sonnet-5']


@pytest.mark.parametrize('model, expected', [
    ('claude-sonnet-5', True),
    ('claude-sonnet-5-20261101', True),
    ('claude-sonnet-50', False),
    ('claude-sonnet-4-5', False),
    (None, False),
])
def test_is_sonnet5_matches_only_sonnet_5_ids(model, expected):
    assert V.is_sonnet5(model) is expected


@pytest.mark.parametrize('model, expected', [
    ('Claude-Opus-4', True),
    ('anthropic/fable', True),
    ('Sonnet', True),
    ('HAIKU', True),
    ('fable', True),
    ('', False),
    ('<synthetic>', False),
    ('deepseek-v3', False),
])
def test_is_anthropic_model_is_case_insensitive_and_skips_empty_and_synthetic(model, expected):
    assert V.is_anthropic_model(model) is expected


@pytest.mark.parametrize('model, expected', [
    (None, False),
    ('', False),
    ('deepseek-v3', True),
    ('claude-opus-4', False),
    ('<synthetic>', False),
])
def test_is_provider_model(model, expected):
    assert V.is_provider_model(model) is expected


def test_load_assistant_turns_keeps_assistant_lines_and_tolerates_gaps(tmp_path):
    path = _jsonl(tmp_path / 't.jsonl', [
        '',
        'not json at all',
        json.dumps({'type': 'user', 'message': {'model': 'claude-opus-4'}, 'uuid': 'x'}),
        _turn(None, sidechain=None, uuid='nomsg'),
        _turn('deepseek-v3', sidechain=True, uuid='side'),
    ])
    assert V.load_assistant_turns(str(path)) == [
        {'model': None, 'sidechain': False, 'uuid': 'nomsg'},
        {'model': 'deepseek-v3', 'sidechain': True, 'uuid': 'side'},
    ]


def test_newest_transcript_exits_with_error_when_none_found(monkeypatch, tmp_path):
    monkeypatch.setattr(V, 'CONFIG_PROJECTS', str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        V.newest_transcript()
    assert str(exc.value).startswith('ERROR: no transcript found in ')


def test_newest_transcript_returns_largest_mtime(monkeypatch, tmp_path):
    monkeypatch.setattr(V, 'CONFIG_PROJECTS', str(tmp_path))
    old = _jsonl(tmp_path / 'old.jsonl', ['{}'])
    new = _jsonl(tmp_path / 'new.jsonl', ['{}'])
    _jsonl(tmp_path / 'notes.txt', ['{}'])
    os.utime(old, (1_000_000_000, 1_000_000_000))
    os.utime(new, (2_000_000_000, 2_000_000_000))
    assert V.newest_transcript() == str(new)


def _run_main(monkeypatch, capsys, argv):
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(SystemExit) as exc:
        V.main()
    return exc.value.code, capsys.readouterr().out


def test_main_clean_transcript_prints_summary_and_passes(monkeypatch, capsys, tmp_path):
    path = _jsonl(tmp_path / 'clean.jsonl', [
        _turn('deepseek-v3', uuid='m1'),
        _turn('claude-sonnet-5', sidechain=True, uuid='a1'),
    ])
    code, out = _run_main(monkeypatch, capsys, ['verify', str(path)])
    assert code == 0
    assert 'TRANSCRIPT: %s' % path in out
    assert "MAIN MODELS: ['deepseek-v3']" in out
    assert "AGENT/SKILL MODELS: ['claude-sonnet-5']" in out
    assert 'MAIN VIOLATIONS: 0' in out and 'AGENT/SKILL VIOLATIONS: 0' in out
    assert out.rstrip().endswith('RESULT: PASS')


def test_main_violation_prints_one_line_each_and_fails(monkeypatch, capsys, tmp_path):
    path = _jsonl(tmp_path / 'bad.jsonl', [
        _turn('claude-opus-4', uuid='m9'),
        _turn('deepseek-v3', sidechain=True, uuid='a9'),
    ])
    code, out = _run_main(monkeypatch, capsys, ['verify', str(path)])
    assert code == 1
    assert 'MAIN VIOLATIONS: 1' in out and 'AGENT/SKILL VIOLATIONS: 1' in out
    assert '  - [main] claude-opus-4 (uuid=m9)' in out
    assert '  - [agent] deepseek-v3 (uuid=a9)' in out
    assert out.rstrip().endswith('RESULT: FAIL')


def test_main_without_argument_checks_the_newest_transcript(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(V, 'CONFIG_PROJECTS', str(tmp_path))
    path = _jsonl(tmp_path / 'only.jsonl', [_turn('deepseek-v3', uuid='m1')])
    code, out = _run_main(monkeypatch, capsys, ['verify'])
    assert code == 0
    assert 'TRANSCRIPT: %s' % path in out
