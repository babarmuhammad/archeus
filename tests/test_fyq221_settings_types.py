"""Strict xfail probe (fyq221, Q170): POST /api/settings stores a wrong-typed value for a
generic key. A key whose default is int, float, bool or str must refuse a value of
another type with BadRequest (HTTP 400). A key whose default is None stays free-form.
"""

import pytest

from claude_sessions import config, gui
from claude_sessions.gui_api import BadRequest


@pytest.fixture
def saved(monkeypatch):
    out = []
    monkeypatch.setattr(gui, 'load_settings', lambda: dict(config._DEFAULT_SETTINGS))
    monkeypatch.setattr(gui, 'save_settings', lambda s: out.append(dict(s)) or True)
    return out


@pytest.mark.xfail(strict=True, reason=(
    'Q170: the generic settings loop stores any value; a str sent for an int key '
    '(memory_lessons_ttl) is saved and not refused with BadRequest'))
def test_a_wrong_typed_value_for_a_typed_key_is_refused(saved):
    with pytest.raises(BadRequest):
        gui._api_settings({}, {'memory_lessons_ttl': 'thirty'})
    assert not saved


@pytest.mark.xfail(strict=True, reason=(
    'Q170: a str sent for a bool key (notifications) is saved and not refused'))
def test_a_string_for_a_bool_key_is_refused(saved):
    with pytest.raises(BadRequest):
        gui._api_settings({}, {'notifications': 'off'})
    assert not saved


@pytest.mark.xfail(strict=True, reason=(
    'Q170: a bool sent for an int key (surface) is saved and not refused; bool is an int '
    'subclass in Python, so the check must exclude it'))
def test_a_bool_for_an_int_key_is_refused(saved):
    with pytest.raises(BadRequest):
        gui._api_settings({}, {'surface': True})
    assert not saved


def test_a_null_for_a_key_with_none_default_is_still_stored(saved):
    gui._api_settings({}, {'memory_max_calls': None})
    assert saved[-1]['memory_max_calls'] is None


def test_matching_types_are_stored(saved):
    gui._api_settings({}, {'notifications': False, 'memory_lessons_ttl': 7,
                           'rotate_threshold': 95, 'motion': 'reduced'})
    s = saved[-1]
    assert (s['notifications'], s['memory_lessons_ttl'], s['rotate_threshold'],
            s['motion']) == (False, 7, 95, 'reduced')
