"""R52 probes for the Qwen T-2210 review, policy engine: an expired rule when the context
carries no clock (archeus/core/policy/engine.py:78 in _one). The matcher is faked so the
only thing decided is the expiry conjunct; the control test shows the fixture grants an
unexpired ALLOW and so the xfail is the expiry alone.
"""

from types import SimpleNamespace

import pytest

from archeus.core.policy import engine


def _rule(expires_at):
    return {'id': 'usr_rule', 'action_class': 'exec', 'scope_level': 'GLOBAL', 'scope_ref': None,
            'source': 'user', 'decision': 'ALLOW', 'locked': False, 'expires_at': expires_at,
            'outside': 'ASK'}


ACTION = SimpleNamespace(action_class='exec', canonical_dict=lambda: {})


@pytest.fixture(autouse=True)
def _match_everything(monkeypatch):
    monkeypatch.setattr(engine.R, 'matches', lambda r, action: True)


def test_control_an_unexpired_allow_grants_when_the_clock_is_given():
    got = engine._one(ACTION, 'exec', {'candidates': [_rule(None)], 'now': '2026-11-18T00:00:00Z'})
    assert got['decision'] == 'ALLOW'


def test_control_an_expired_allow_is_dropped_when_the_clock_is_given():
    got = engine._one(ACTION, 'exec', {'candidates': [_rule('2020-01-01T00:00:00Z')],
                                       'now': '2026-11-18T00:00:00Z'})
    assert got['decision'] != 'ALLOW'


@pytest.mark.xfail(strict=True, reason='policy/engine.py:78 an expired user ALLOW is kept when the '
                   'context has no now (the expiry conjunct needs a truthy now); fail-open against '
                   'the P9 expiry rule (T-2210 F4)')
def test_an_expired_allow_is_not_granted_when_the_context_has_no_clock():
    got = engine._one(ACTION, 'exec', {'candidates': [_rule('2020-01-01T00:00:00Z')]})
    assert got['decision'] != 'ALLOW'
