"""R52 NaN/Infinity sweep of claude_sessions: where a JSON-read number reaches a
comparison or a cap. Python's json accepts NaN, Infinity and -Infinity, and a
comparison with NaN is always False, so an unguarded limit check passes.

The probes pin two facts. The parser accepts the tokens (so every guard has to
refuse them). The headless budget cap refuses a non-finite value and passes no
budget argument, which is current behaviour and an owner question: a corrupt cap
reads as no cap rather than as a refusal to spend. It is pinned, not xfailed.
"""

import json

import pytest

from claude_sessions import config as _c
from claude_sessions import llmcall


def test_json_accepts_the_non_finite_tokens_that_every_guard_must_refuse():
    assert json.loads('{"x": NaN}')['x'] != json.loads('{"x": NaN}')['x']


@pytest.mark.parametrize('token', ['NaN', 'Infinity', '-Infinity'])
def test_a_non_finite_headless_budget_cap_falls_back_to_one_dollar(monkeypatch, token):
    monkeypatch.setattr(_c, 'load_settings', lambda: json.loads('{"headless_budget_usd": %s}' % token))
    assert llmcall.budget_args() == ['--max-budget-usd', '1']
