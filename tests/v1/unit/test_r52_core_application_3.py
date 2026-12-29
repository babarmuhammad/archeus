"""R52 probes for archeus/core/application/graph.py (the repository graph's argument types
and the tree's node cap and focus) and commands.py (the PauseBatch read with none, the
PIN comparison, the one-line guard of a hold), and work.py's state guard. Fakes for the
rows and the store only; the argument checks run before any read.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands, graph, work
from archeus.core.application.lifecycle import IllegalTrigger
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)


@pytest.mark.parametrize('depth,limit', [(True, 500), (1, True), (1.0, 500), (1, '5')],
                         ids=['bool-depth', 'bool-limit', 'float-depth', 'text-limit'])
def test_a_repository_graph_takes_integer_depth_and_limit_before_it_reads_anything(depth, limit):
    class NoRead:
        def execute(self, *a):
            raise AssertionError('the store was read')
    with pytest.raises(ValueError, match='integers'):
        graph.repository_graph(NoRead(), 'rep_1', None, focus='src', depth=depth, limit=limit)


def test_a_repository_graph_focus_must_be_text_before_anything_is_read():
    with pytest.raises(ValueError, match='focus is a path'):
        graph.repository_graph(None, 'rep_1', None, focus=None)


def test_a_tree_keeps_directories_first_and_counts_what_the_cap_hid():
    payload = {'files': ['a/x.py', 'a/y.py', 'b.py']}
    out = graph._tree(payload, '', 1, 1)
    assert [n['id'] for n in out['nodes']] == ['a']
    assert out['hidden'] and out['hidden'][0]['count'] == 1
    assert out['truncated'] is True


def test_a_tree_focused_on_a_file_is_that_one_file_with_no_counts():
    out = graph._tree({'files': ['src/a.py', 'src/b.py']}, 'src/a.py', 1, 10)
    assert [(n['kind'], n['id']) for n in out['nodes']] == [('file', 'src/a.py')]
    assert 'counts' not in out['nodes'][0]


def test_a_tree_focused_on_a_path_nothing_holds_is_not_found():
    with pytest.raises(graph.NotFound):
        graph._tree({'files': ['src/a.py']}, 'docs', 1, 10)


def test_a_pause_batch_read_with_no_batch_holds_no_mission(db):
    with db.read() as conn:
        assert commands.resumable(conn) == (None, [])


@pytest.mark.parametrize('pin', ['', None, 123456],
                         ids=['empty', 'none', 'not-text'])
def test_a_pin_that_is_not_a_non_empty_text_never_matches_a_record(pin):
    assert commands.pin_matches('pbkdf2$1$00$00', pin) is False


def test_a_guard_refuses_a_row_in_the_wrong_state_with_the_state_it_found():
    row = SimpleNamespace(entity=SimpleNamespace(state='EXECUTING'))
    with pytest.raises(IllegalTrigger):
        work._require('mission', row, ('APPROVAL_REQUIRED',), 'edit_plan')
