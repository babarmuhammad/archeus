"""The terminal's `?` and Control > Help (inventory row 55): the places and every
reserved key, made from the tables that define them."""

import pytest

from archeus.cli.tui import app as A
from archeus.cli.tui._tables import CONTROL_SECTIONS, DESTINATIONS

from .conftest import app_on, plain, press


def flat(text):
    return ' '.join(text.split())


def test_the_help_lists_the_places_and_every_reserved_key_at_the_smallest_width(core):
    app = app_on(core, size=(A.MIN_WIDTH, 24))
    press(app, '?')
    said = flat(plain(app))
    for d in DESTINATIONS:
        assert flat('%s %s %s' % (d['tui'], d['label'], d['blurb'])) in said, d['label']
    assert 'Any key closes this.' in said, 'the overlay fits a 24-line terminal'
    for key, does in A.RESERVED.items():
        assert flat('%s %s' % (key, does)) in said, key


@pytest.mark.parametrize('width', [A.MIN_WIDTH, 80, 100])
def test_a_key_stays_on_the_line_of_what_it_does(core, width):
    app = app_on(core, size=(width, 40))
    press(app, '?')
    for key, does in A.RESERVED.items():
        assert any('%s %s' % (key, does) in line for line in plain(app).split('\n')), key


def test_a_reserved_key_cannot_be_left_out(core, monkeypatch):
    monkeypatch.setitem(A.RESERVED, 'z', 'an added key')
    app = app_on(core)
    press(app, '?')
    assert 'z an added key' in flat(plain(app))


def test_control_help_says_what_each_section_is_for(core):
    app = app_on(core, size=(100, 80))
    app.go({'view': 'control', 'section': 'help'})
    said = flat(plain(app))
    for s in CONTROL_SECTIONS:
        assert flat('%s %s' % (s['label'], s['blurb'])) in said, s['label']
    for key, does in A.RESERVED.items():
        assert flat('%s %s' % (key, does)) in said, key
    assert 'archeus --help' in said
