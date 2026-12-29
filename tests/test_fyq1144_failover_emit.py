"""failover._emit: the log cap holds when the rename is refused, and a failing settings read
cannot break a log line (fyq1144, Qwen T-2569 F7 and F1)."""

import json

import pytest

from claude_sessions import config as _c
from claude_sessions import failover


@pytest.mark.xfail(strict=True, reason='OWNER: a refused rename keeps the log growing (Windows, '
                   'held file); pinned policy in test_t9319 says never truncate. Owner to pick: '
                   'truncate and drop the old generation, or cap the append size')
def test_an_over_cap_log_is_truncated_when_it_cannot_be_renamed(monkeypatch, tmp_path):
    p = tmp_path / 'failover.log'
    monkeypatch.setattr(failover, 'log_path', lambda: str(p))

    def held(src, dst):
        raise PermissionError('held open by another process')
    monkeypatch.setattr(failover.os, 'replace', held)
    p.write_bytes(b'x' * (failover._LOG_MAX + 1))
    failover._emit('fresh')
    assert p.read_text(encoding='utf-8') == 'fresh\n'


def test_a_failing_settings_read_never_breaks_a_log_line(monkeypatch, tmp_path, capsys):
    p = tmp_path / 'failover.log'
    monkeypatch.setattr(failover, 'log_path', lambda: str(p))
    monkeypatch.setattr(failover, '_SERVING', 'prof-1')

    def unreadable(_id):
        raise RuntimeError('settings unreadable')
    monkeypatch.setattr(_c, 'provider_profile', unreadable)
    failover._emit('HTTP 429 -> next')
    assert 'HTTP 429 -> next' in capsys.readouterr().out
    assert p.read_text(encoding='utf-8') == 'HTTP 429 -> next\n'


def test_the_profile_key_is_masked_before_the_upstream_text_is_cut():
    key = 'sk-' + 'k' * 97
    raw = json.dumps({'error': {'message': 'bad key ' + key}}).encode('utf-8')
    msg = failover._brief(raw, key)
    assert key[:20] not in msg and 'bad key' in msg
