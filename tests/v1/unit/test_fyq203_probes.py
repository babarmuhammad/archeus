"""Probes for owner question 335: a repeated assistant block that carries
isApiErrorMessage counts once, the same as its response count and usage."""

import json

import pytest

from harness import Sandbox
from claude_sessions import sessions


def _api_error(msg_id):
    return {'type': 'assistant', 'isApiErrorMessage': True,
            'timestamp': '2026-11-18T10:00:00Z',
            'message': {'id': msg_id, 'role': 'assistant', 'model': 'claude-sonnet-5',
                        'content': [{'type': 'text', 'text': 'api glitch'}]}}


@pytest.mark.xfail(strict=True, reason=(
    'owner question 335: _fold_claude counts api_errors per block, so a repeated '
    'block of one response counts twice'))
def test_repeated_api_error_block_counts_once(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'api-error-repeat.jsonl'
    f.write_text('\n'.join(json.dumps(_api_error('msg_e1')) for _ in range(2)) + '\n',
                 encoding='utf-8')
    assert sessions._parse_session(str(f))['api_errors'] == 1


def test_api_errors_of_two_responses_both_count(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'api-error-two.jsonl'
    f.write_text('\n'.join(json.dumps(_api_error(m)) for m in ('msg_e1', 'msg_e2')) + '\n',
                 encoding='utf-8')
    assert sessions._parse_session(str(f))['api_errors'] == 2
