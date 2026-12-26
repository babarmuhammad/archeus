"""fyq698 triage: OWNER pins (strict xfail). Each states the behaviour the review
asks for; the owner decides whether it is wanted for every backend / probe."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9356 F1): stream_options '
                   'include_usage is not sent; backend support matrix unknown')
def test_streamed_upstream_request_asks_for_usage():
    from claude_sessions import gateway
    out = gateway.to_openai_request({'model': 'm', 'stream': True,
                                     'messages': [{'role': 'user', 'content': 'hi'}]})
    assert out.get('stream_options') == {'include_usage': True}


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9337 #2): probe exits 0 when no '
                   'hotkey event was seen; exit contract needs an owner ruling')
def test_hotkey_probe_fails_when_no_event_arrives(monkeypatch):
    import importlib
    probe = importlib.import_module('tools.probe_hotkey')

    class U32:
        def RegisterHotKey(self, *a):
            return True

        def UnregisterHotKey(self, *a):
            return True

    key = probe.parse_key('ctrl+alt+space')
    clock = iter([0.0, 0.0, 2.0, 2.0, 2.0]).__next__
    code = probe.run(U32(), key, 'hold', 1, last_error=lambda: 0,
                     elevation=lambda: 'no', clock=lambda: clock(), sleep=lambda s: None,
                     out=lambda *a, **k: None)
    assert code == 1
