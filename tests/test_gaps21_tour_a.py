"""T-1670 — round-24 gap probes for claude_sessions/tour.py.

Probes for selector and link branches the existing tests/test_tour.py leaves open:

 1. :272-274  steps() takes the name case-insensitively, and a non-string
              selector (a list, an int, a bool) falls back to SHORT and never
              raises. The existing test covers only None, '' and a bad name.
 2. :281-286  docs_url() builds the exact directory URL, and returns '' for an
              empty, missing or None `docs` value without touching the step.
 3. :61-63    every step's `key` is either '' or one terminal key: a single
              character or 'Enter'. The terminal UI prints this value as the
              shortcut, so a multi-character label would be printed wrongly.

Seams: none. The module is pure data and pure functions.
"""

import copy

import pytest

from claude_sessions import tour

ALL_STEPS = [s for name in tour.names() for s in tour.steps(name)]


@pytest.mark.parametrize('selector', ['LONG', 'Long', 'lOnG'])
def test_the_tour_name_is_matched_regardless_of_case(selector):
    assert tour.steps(selector) is tour.LONG


@pytest.mark.parametrize('selector', [['long'], 0, 1, True, {'long': 1}])
def test_a_non_string_selector_is_the_short_tour_and_never_raises(selector):
    assert tour.steps(selector) == tour.SHORT


def test_docs_url_is_the_directory_form_of_the_manual_page():
    step = {'docs': 'memory'}
    assert tour.docs_url(step) == 'https://docs.claudectl.space/memory/'
    assert tour.docs_url(step) == tour.DOCS_BASE + '/memory/'


@pytest.mark.parametrize('step', [{'docs': ''}, {'docs': None}, {}])
def test_a_step_without_a_manual_page_has_no_link(step):
    before = copy.deepcopy(step)
    assert tour.docs_url(step) == ''
    assert step == before


@pytest.mark.parametrize('step', ALL_STEPS, ids=lambda s: s['id'])
def test_every_step_key_is_blank_a_single_character_or_enter(step):
    key = step['key']
    assert key == '' or len(key) == 1 or key == 'Enter', key
