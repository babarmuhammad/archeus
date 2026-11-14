"""T-1805: uncovered branches of `archeus/core/application/replay.py` left open by
test_gaps14_core_application_replay_a.py (T-1476) and test_gaps_core_application_replay.py:
the undeclared-state fallback of `category` (replay.py:94-95), a recorded row whose
retained transition matches but does not settle (replay.py:116-118), a recorded row
with no retained event (replay.py:107-108), and the checkpoint file-list shapes of
`_files` for a missing execution, a marker-only list and a seeded import with a
left-out count (replay.py:138-152).

Fake conn only (one `execute` returning a canned row) and plain dicts: no database,
no clock, no subprocess, nothing platform-specific. Every probe passes on the
current source; none is an xfail.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import replay
from archeus.core.domain import ids


class _Conn:
    def __init__(self, row):
        self.row = row

    def execute(self, sql, args):
        return SimpleNamespace(fetchone=lambda: self.row)


def _event(payload, actor_kind='system', seq=7):
    return {'payload': json.dumps(payload), 'actor_kind': actor_kind,
            'actor_id': ids.new_id('principal'), 'seq': seq}


def _checkpoint(files):
    return SimpleNamespace(id=ids.new_id('checkpoint'), execution_id=ids.new_id('execution'),
                           task_id=ids.new_id('task'), files_changed=tuple(files))


def _seeded_import():
    return SimpleNamespace(seed_revision='a' * 40, import_revision='b' * 40, isolated=False)


@pytest.mark.parametrize('machine, state', [
    ('execution', 'NOPE'),
    ('nope', 'PASSED'),
])
def test_an_undeclared_pair_answers_unknown(machine, state):
    """replay.py:94-95 (`_CATEGORY.get((machine, state), 'UNKNOWN')`). A state no
    table row names must answer UNKNOWN, never a guessed category. Default to
    RECORDED or INTENDED and an unknown row certifies intent it never had."""
    assert replay.category(machine, state) == 'UNKNOWN'


def test_a_retained_transition_that_matches_but_does_not_settle_keeps_the_durable_row():
    """replay.py:114-118 (`matches` true, trigger not in _SETTLEMENT, answer not
    RECONCILED). The verification RUNNING -> PASSED 'all_checks_pass' edge is real
    and lands on PASSED (RECORDED): the row keeps its durable answer, reads reason
    'durable_row', and is marked as a transition that does not reconcile, with no
    settler. Set `answer` to RECONCILED here and the answer and settler change."""
    entity = SimpleNamespace(id=ids.new_id('verification'))
    row = _event({'from': 'RUNNING', 'to': 'PASSED', 'trigger': 'all_checks_pass'})
    rec = replay._record(_Conn(row), entity, 'verification', 'PASSED', 0)
    assert (rec['answer'], rec['reason']) == ('RECORDED', 'durable_row')
    assert (rec['settled_by'], rec['settlement_reason'], rec['settlement_seq']) == (
        'unknown', 'transition_does_not_reconcile', None)


def test_a_recorded_row_with_no_retained_event_is_durable_with_no_transition():
    """replay.py:107-108 with floor 0 (`'no_retained_transition' if floor else`). No
    state_changed event survives for a RECORDED row: the answer still comes from its
    category (RECORDED, 'durable_row'), and nothing is claimed as settled. A floor of
    0 means nothing was pruned, so the reason must not say 'retained_event_prefix_pruned'."""
    entity = SimpleNamespace(id=ids.new_id('verification'))
    rec = replay._record(_Conn(None), entity, 'verification', 'PASSED', 0)
    assert (rec['answer'], rec['reason']) == ('RECORDED', 'durable_row')
    assert (rec['settled_by'], rec['settlement_reason'], rec['settlement_seq']) == (
        'unknown', 'no_retained_transition', None)


def test_a_checkpoint_whose_execution_row_is_absent_keeps_its_files_as_unknown():
    """replay.py:145-146 with `execution is None` (`paths` false, and the summary
    branch needs an execution). The files are kept as written and the shape reads
    'unknown'; a missing execution never upgrades the list to 'paths' or 'summary'."""
    out = replay._files(_checkpoint(['M a.py', 'D b.py']), None)
    assert out['files_are'] == 'unknown'
    assert out['files_changed'] == ['M a.py', 'D b.py']
    assert out['left_out'] == 0


def test_a_list_holding_only_the_left_out_marker_is_empty_and_unknown():
    """replay.py:140-143 and 147 (`if not files`). A checkpoint whose only entry is the
    marker '… and 4 more' has no paths: the marker is popped as a count (left_out 4),
    the list is empty, and the shape is 'unknown' even for a seeded and imported run.
    Drop the pop and the marker is listed as a file."""
    out = replay._files(_checkpoint(['… and 4 more']), _seeded_import())
    assert out['files_changed'] == []
    assert out['left_out'] == 4
    assert out['files_are'] == 'unknown'


def test_a_seeded_import_with_a_left_out_marker_keeps_paths_and_counts_the_rest():
    """replay.py:140-146. A seeded and imported run with 29 paths and the trailing
    marker '… and 2 more' answers 'paths' over the kept entries; the marker is removed
    from the list and reported as left_out 2, and the record is still not complete."""
    kept = [f'M f{i}.py' for i in range(29)]
    out = replay._files(_checkpoint(kept + ['… and 2 more']), _seeded_import())
    assert out['files_changed'] == kept
    assert out['left_out'] == 2
    assert out['files_are'] == 'paths'
    assert (out['complete'], out['item_limit']) == (False, 30)
