"""T-1649: gap probe for archeus/core/application/authorization.py's simulated rules
(1100-1115): the defaults a request's extra rule takes when it names none of them.

Probes already pinned by name elsewhere (request_start by flag, simulate's no-write
guarantee, the malformed-rule error, the mission.start branch) are not repeated here.
The owner lookup is monkeypatched, so the probe reads no database.
"""

from types import SimpleNamespace

from archeus.core.application import authorization as A


def test_simulated_rule_takes_the_owner_or_the_stand_in_and_defaults_the_rest(monkeypatch):
    rule = {'scope_level': 'USER', 'action_class': 'mission.start', 'decision': 'ALLOW'}
    monkeypatch.setattr(A, 'owner', lambda conn: None)
    r = A._simulated_rule(None, 3, dict(rule), 'user_standin')
    assert r['scope_ref'] == 'user_standin'
    assert (r['id'], r['source'], r['outside'], r['expires_at']) == (
        'simulated:3', 'user', 'ASK', None)

    monkeypatch.setattr(A, 'owner', lambda conn: SimpleNamespace(id='user_owner'))
    owned = A._simulated_rule(None, 0, dict(rule, outside='DENY',
                                            expires_at='2026-12-01T00:00:00+00:00'),
                              'user_standin')
    assert owned['scope_ref'] == 'user_owner'
    assert owned['outside'] == 'DENY' and owned['expires_at'].startswith('2026-12-01')
    assert owned['id'] == 'simulated:0'
