"""Owner round 52, Q120: a non-finite headless budget cap (a hand-edited NaN or Infinity in
settings.json) must not leave the billed call unbounded. It falls back to a small finite cap
of 1 USD, never to no cap (owner answer on Q120, clarified).
"""

import json

import pytest

from claude_sessions import config as _c
from claude_sessions import llmcall


@pytest.mark.parametrize('token', ['NaN', 'Infinity', '-Infinity'])
def test_q120_a_non_finite_cap_falls_back_to_one_dollar(monkeypatch, token):
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: json.loads('{"headless_budget_usd": %s}' % token))
    assert llmcall.budget_args() == ['--max-budget-usd', '1']
