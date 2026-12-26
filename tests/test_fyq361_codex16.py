"""Codex round 16: re-attestation vs release, quoted git config whitespace, skipped status count."""

import logging
import re
import types

from archeus.api import origin
from archeus.core.execution import origin as exec_origin
from archeus.node import attest as _attest
from archeus.node import origin_windows as ow
from claude_sessions import repos

PORT = 54321
CORE = ('127.0.0.1', 8731)
NOW = 1000.0


def _binding():
    return _attest.ProcessBinding(PORT, 10, 5.0, NOW, False)


def test_a_release_during_the_clock_stall_before_reattest_leaves_no_entry(monkeypatch):
    backend = None
    ctx = origin.ConnectionContext(object(), CORE, ('127.0.0.1', PORT), 'g16')
    calls = []

    def attest_peer(**kwargs):
        calls.append(kwargs)
        return _attest.AttestResult(True, _binding(), ())

    def stalled_clock():
        backend.release(ctx, ev)
        return NOW

    monkeypatch.setattr(_attest, 'attest_peer', attest_peer)
    monkeypatch.setattr(_attest, 'binding_valid',
                        lambda binding, **kw: _attest.AttestResult(
                            False, None, (_attest.EXPIRED,)))
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda port: {'remote_port': port, 'clock': stalled_clock},
        recheck_kwargs=lambda: {'clock': lambda: NOW})
    backend = ow.WindowsOriginBackend(readers=readers)
    ev = backend.attest(ctx)
    assert backend.valid(ctx, ev) is False
    assert len(calls) == 1
    assert ctx.accept_generation not in backend._rebound


def test_quoted_config_value_keeps_its_trailing_space():
    assert repos._cfg_value('"../../module "') == '../../module '
    assert repos._cfg_value('"../../module " # note') == '../../module '
    assert repos._cfg_value('../module   ') == '../module'
    assert repos._cfg_value('"a" "b "') == 'a b '


def test_skipped_status_lines_are_counted_in_the_log(caplog):
    with caplog.at_level(logging.WARNING, logger='archeus.execution'):
        result = exec_origin.classify(['A a.py', '', '? x', 'M b.py', 'X y'], 3)
    assert result['origin'] == {'repo': 2, 'agent_added': 1, 'agent_modified': 1,
                                'agent_deleted': 0}
    messages = [r.getMessage() for r in caplog.records if r.name == 'archeus.execution']
    assert any(re.search(r'\b3\b', m) for m in messages), messages


def test_no_skipped_status_logs_nothing(caplog):
    with caplog.at_level(logging.WARNING, logger='archeus.execution'):
        exec_origin.classify(['A a.py', 'D b.py'], 2)
    assert not [r for r in caplog.records if r.name == 'archeus.execution']
