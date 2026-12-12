"""Codex delta53c #1: fyq1539 widened entities.CONTROL, and the one-line check also runs when
a stored row is decoded, so a Project named before then with a zero-width space no longer
loaded. Stored rows and unchanged fields keep the rule they were written under (control
characters and line breaks); a new or changed one-line value gets the full set."""
import pytest

from archeus.core.domain import entities, ids


def _project(name):
    return entities.Project(id=ids.new_id('project'), workspace_id=ids.new_id('workspace'),
                            name=name)


def _decoded(fn):
    a, b = entities.STORED.set(True), entities.DECODED.set(True)
    try:
        return fn()
    finally:
        entities.DECODED.reset(b)
        entities.STORED.reset(a)


def test_a_stored_name_with_a_zero_width_space_still_loads():
    p = _decoded(lambda: _project('my\u200bproject'))
    assert p.name == 'my\u200bproject'


def test_a_stored_name_with_a_line_break_is_still_refused():
    with pytest.raises(ValueError):
        _decoded(lambda: _project('my\nproject'))


def test_a_new_name_with_a_zero_width_space_is_refused():
    with pytest.raises(ValueError):
        _project('my\u200bproject')


def test_an_old_row_stays_updatable_when_its_name_is_not_changed():
    old = _decoded(lambda: _project('my\u200bproject'))
    assert entities.rebuilt(old, state='ARCHIVED').state == 'ARCHIVED'


def test_a_changed_name_gets_the_full_rule_on_update():
    old = _decoded(lambda: _project('plain'))
    with pytest.raises(ValueError):
        entities.rebuilt(old, name='new\u202ename')
