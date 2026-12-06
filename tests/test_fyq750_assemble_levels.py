"""assemble() hands select() the levels it validated, even when they are a one-shot iterator.

Finding fyq750 #351-3. The validation `set(levels) <= set(P.LEVELS)` consumed an iterator,
so select() saw no levels and every candidate was excluded as out of scope.
"""
import pytest

from archeus.core.context import assemble


def _gathered(monkeypatch):
    monkeypatch.setattr(assemble, 'gather', lambda conn, kind, id_, homes: {
        'workspace_id': 'ws', 'project_id': None, 'as_of_seq': 0, 'as_of_at': None})


def _spy_select(monkeypatch):
    seen = []

    def select(gathered, *, query=None, levels=None, limit_tokens=None):
        seen.append(tuple(levels))
        return {'items': [], 'levels': [], 'excluded': []}

    monkeypatch.setattr(assemble, 'select', select)
    return seen


def test_a_tuple_of_levels_reaches_select_whole(monkeypatch):
    _gathered(monkeypatch)
    seen = _spy_select(monkeypatch)
    assemble.assemble(None, 'mission', 'mis_x', query='q', levels=('L0', 'L1'), limit_tokens=4000)
    assert seen == [('L0', 'L1')]


def test_a_one_shot_iterator_of_levels_reaches_select_whole(monkeypatch):
    _gathered(monkeypatch)
    seen = _spy_select(monkeypatch)
    assemble.assemble(None, 'mission', 'mis_x', query='q', levels=iter(('L0', 'L1')),
                      limit_tokens=4000)
    assert seen == [('L0', 'L1')]


def test_a_level_that_is_not_one_of_theirs_is_still_refused(monkeypatch):
    _gathered(monkeypatch)
    _spy_select(monkeypatch)
    with pytest.raises(ValueError, match='levels are'):
        assemble.assemble(None, 'mission', 'mis_x', query='q', levels=iter(('L0', 'L9')),
                          limit_tokens=4000)


def test_a_non_iterable_levels_is_still_refused(monkeypatch):
    _gathered(monkeypatch)
    _spy_select(monkeypatch)
    with pytest.raises(ValueError, match='levels are'):
        assemble.assemble(None, 'mission', 'mis_x', query='q', levels=5, limit_tokens=4000)
