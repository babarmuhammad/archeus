"""R52 probes for three archeus/core/application modules by size (executions.py, resources.py,
conversation.py), on their outside-input helpers: the provider usage figures that reach the
ledger (executions._usage), a provider's limit reset as the ledger stores it
(executions.limit_until, limit_passed), a text cut that must not split a home
(homes.cut_safe, resources.cut_bound), and the blank-message refusal of a user turn
(conversation.post_message, which refuses before it touches the store). Pure calls only.
"""

import math
from types import SimpleNamespace

import pytest

from archeus.core.application import conversation, executions, resources
from archeus.core.homes import Homes, cut_safe

NOW = 1_800_000_000.0


@pytest.mark.parametrize('usage,want', [
    ({'input_tokens': 5, 'output_tokens': 7, 'cache_read_input_tokens': 2,
      'cache_creation_input_tokens': 1, 'total_cost_usd': 0.25},
     {'tokens_in': 5, 'tokens_out': 7, 'cache_read': 2, 'cache_write': 1, 'cost_usd': 0.25}),
    ({'tokens_in': True, 'tokens_out': -1, 'cache_read': 1.5, 'unknown': 9}, {}),
    ({'total_cost_usd': math.inf}, {}),
    ({'total_cost_usd': -0.5}, {}),
    ({'total_cost_usd': 0}, {'cost_usd': 0}),
    (None, {}),
], ids=['aliases', 'bool-negative-float-unknown', 'infinite-cost', 'negative-cost',
        'zero-cost', 'no-usage'])
def test_provider_usage_is_taken_only_as_non_negative_counts_and_finite_cost(usage, want):
    assert executions._usage(usage) == want


def test_a_reset_already_past_holds_the_default_window_not_the_past_time():
    assert executions.limit_until('2001-01-01T00:00:00Z', NOW) == \
        executions._iso(NOW + executions.LIMIT_DEFAULT_S)


@pytest.mark.parametrize('resets_at,want', [
    ('2099-01-01T02:00:00+02:00', '2099-01-01T02:00:00.000+02:00'),
    ('2099-01-01T00:00:00', '2099-01-01T00:00:00.000Z'),
    ('not a time', None),
    (None, None),
], ids=['offset-kept', 'naive-is-utc', 'garbage-holds-default', 'none-holds-default'])
def test_a_provider_reset_is_stored_in_utc_with_a_z_or_holds_the_default(resets_at, want):
    out = executions.limit_until(resets_at, NOW)
    if want is None:
        assert out == executions._iso(NOW + executions.LIMIT_DEFAULT_S)
    else:
        assert out == want


def test_a_limit_reset_exactly_now_has_come_and_a_garbage_value_counts_as_come():
    assert executions.limit_passed('2027-01-01T00:00:00.000Z', 1_798_761_600.0) is True
    assert executions.limit_passed('not a time', NOW) is True
    assert executions.limit_passed('2099-01-01T00:00:00.000Z', NOW) is False


def test_a_cut_that_would_split_a_registered_home_moves_back_before_it():
    text = 'see C:/Users/me/plan.md'
    homes = Homes(registered_homes=['C:/Users/me'], shorts=lambda p: None)
    assert cut_safe(text, homes, text.index('Users') + 2) == 'see '


def test_a_short_text_is_returned_whole_and_a_cut_counts_code_points_not_bytes(monkeypatch):
    assert resources.cut_bound(None, 'abc', 10) == 'abc'
    monkeypatch.setattr(resources, 'bound_homes', lambda conn, live: Homes())
    emoji = '\U0001F600' * 6
    tx = SimpleNamespace(conn=None, live=(None, ()))
    assert resources.cut_bound(tx, emoji, 4) == '\U0001F600' * 4


@pytest.mark.parametrize('text', ['', '   ', '\u200b\u200b', '\u3164', '\u2800', '\uffa0',
                                  '\u115f\u1160', '\ufeff \u00ad'])
def test_a_blank_user_turn_is_refused_before_the_store_is_touched(text):
    with pytest.raises(ValueError, match='a message has text'):
        conversation.post_message(None, actor=None, text=text)


@pytest.mark.parametrize('text', [None, 7, ['hi']])
def test_a_user_turn_that_is_not_text_is_refused_before_the_store_is_touched(text):
    with pytest.raises(ValueError, match='a message has text'):
        conversation.post_message(None, actor=None, text=text)
