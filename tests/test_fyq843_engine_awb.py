"""fyq843 (T-2391 review 2): an expired ALLOW_WITHIN_BOUNDARY rule is dropped when the context
has no clock, exactly like an expired ALLOW. The round-52 probes only use ALLOW, so this pins
the R.AWB half of the granting tuple in engine._one."""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.core.policy import engine

NOW = '2026-11-18T00:00:00Z'


def _rule(expires_at):
    return {'id': 'usr_rule', 'action_class': 'exec', 'scope_level': 'GLOBAL', 'scope_ref': None,
            'source': 'user', 'decision': engine.R.AWB, 'locked': False, 'expires_at': expires_at,
            'outside': 'ASK', 'boundary': {}}


ACTION = SimpleNamespace(action_class='exec', canonical_dict=lambda: {})


@pytest.fixture(autouse=True)
def _match_everything(monkeypatch):
    monkeypatch.setattr(engine.R, 'matches', lambda r, action: True)


def test_an_expired_awb_rule_is_dropped_when_the_context_has_no_clock():
    got = engine._one(ACTION, 'exec', {'candidates': [_rule('2020-01-01T00:00:00Z')]})
    assert got['deciding_rule'] != 'usr_rule'


def test_control_an_unexpired_awb_rule_decides_when_the_clock_is_given():
    got = engine._one(ACTION, 'exec', {'candidates': [_rule(None)], 'now': NOW})
    assert got['deciding_rule'] == 'usr_rule'
