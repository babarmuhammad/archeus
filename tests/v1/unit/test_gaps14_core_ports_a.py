"""T-1481: the branches of `archeus/core/ports.py` own-call preference that the
existing tests leave open: blank values, the legacy settings read (stripping,
the harness id pass-through, a fresh read on every call), the positional order
of `FixedOwnCallPreference`, and the frozen dataclass. `claude_sessions.config`
is a stand-in in sys.modules, so no real settings store is read."""

import dataclasses
import sys
from types import SimpleNamespace

import pytest

from archeus.core import ports


@pytest.fixture
def settings(monkeypatch):
    s = {}
    monkeypatch.setitem(sys.modules, 'claude_sessions.config',
                        SimpleNamespace(load_settings=lambda: s))
    return s


def test_a_blank_model_or_claude_model_is_no_choice_not_an_empty_string():
    p = ports.OwnCallPreference(harness='pi', model='', claude_model='')
    assert p.model_for('pi') is None
    assert p.model_for('claude_code') is None


@pytest.mark.parametrize('raw, harness', [('pi', 'pi'), ('  ', None), ('', None)])
def test_the_legacy_harness_id_passes_through_or_is_no_choice_when_blank(settings, raw, harness):
    settings.update(headless_harness=raw)
    assert ports.LegacyOwnCallPreference().get().harness == harness


def test_legacy_values_are_stripped_and_a_blank_model_becomes_none(settings):
    settings.update(headless_harness=' pi ', headless_harness_model='  spark/qwen3.8 ',
                    extract_model='\thaiku\n')
    got = ports.LegacyOwnCallPreference().get()
    assert (got.harness, got.model, got.claude_model) == ('pi', 'spark/qwen3.8', 'haiku')


def test_each_get_reads_the_settings_again(settings):
    pref = ports.LegacyOwnCallPreference()
    settings.update(headless_harness='pi', headless_harness_model='a')
    first = pref.get()
    settings.update(headless_harness='codex', headless_harness_model='b')
    assert (first.harness, pref.get().harness, pref.get().model) == ('pi', 'codex', 'b')


def test_fixed_preference_takes_harness_model_then_claude_model_in_that_order():
    fixed = ports.FixedOwnCallPreference('pi', 'spark/qwen3.8', 'haiku')
    assert fixed.get() == ports.OwnCallPreference('pi', 'spark/qwen3.8', 'haiku')
    assert fixed.get() is fixed.get()


def test_own_call_preference_is_frozen_and_defaults_to_no_choice():
    p = ports.OwnCallPreference()
    assert (p.harness, p.model, p.claude_model) == (None, None, None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.harness = 'pi'
