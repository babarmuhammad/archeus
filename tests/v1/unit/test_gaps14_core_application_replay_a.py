"""T-1476: uncovered branches of `archeus/core/application/replay.py` (`category`,
`_record`, `_files`) that test_gaps_core_application_replay.py and
tests/v1/integration/test_replay.py leave open. The settlement, retention, LOST,
NotFound and isolation-shape probes already asserted there are not repeated.

Fake conn only (one `execute` returning a canned event row): no database, no clock,
no subprocess, nothing platform-specific.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import replay
from archeus.core.domain import ids, states


class _Conn:
    def __init__(self, row):
        self.row = row

    def execute(self, sql, args):
        return SimpleNamespace(fetchone=lambda: self.row)


def _event(payload, actor_kind='system', seq=7):
    return {'payload': json.dumps(payload), 'actor_kind': actor_kind,
            'actor_id': ids.new_id('principal'), 'seq': seq}


def test_a_non_settling_edge_into_a_reconciled_state_is_recorded_not_settled():
    """replay.py:124-125 (`elif answer == 'RECONCILED': ... 'recorded_non_reconciliation_edge'`).
    EXPIRED -> CONFIRMED 'revalidated' is a real knowledge_item edge (states.py) into a
    RECONCILED state, but 'revalidated' is not in _SETTLEMENT, so it must not certify
    anything. Drop the elif and the row answers RECONCILED with no settler."""
    assert ('EXPIRED', 'CONFIRMED', 'revalidated') in [
        (f, t, tr) for f, t, tr, _g in states.edges('knowledge_item')]
    entity = SimpleNamespace(id=ids.new_id('knowledge_item'))
    row = _event({'from': 'EXPIRED', 'to': 'CONFIRMED', 'trigger': 'revalidated'})
    rec = replay._record(_Conn(row), entity, 'knowledge_item', 'CONFIRMED', None)
    assert (rec['answer'], rec['reason']) == ('RECORDED', 'recorded_non_reconciliation_edge')
    assert (rec['settled_by'], rec['settlement_reason'], rec['settlement_seq']) == (
        'unknown', 'transition_does_not_reconcile', None)


@pytest.mark.parametrize('files', [('M a.py', 3), ('M a.py', '(not measured: 40 KB)')],
                         ids=['non-str-entry', 'not-measured-entry'])
def test_a_paths_shape_never_survives_an_entry_that_is_not_a_path(files):
    """replay.py:143-144 (`if not files or any(not isinstance(f, str) or
    f.startswith('(not measured:') ...): shape = 'unknown'`). A seeded and imported
    execution would answer 'paths' by line 140; one unmeasured or non-string entry
    must still downgrade the whole list. Drop the `any(...)` and the checkpoint keeps
    its 'paths' answer over a value that is not a path."""
    execution = SimpleNamespace(seed_revision='a' * 40, import_revision='b' * 40, isolated=False)
    checkpoint = SimpleNamespace(id=ids.new_id('checkpoint'), execution_id=ids.new_id('execution'),
                                 task_id=ids.new_id('task'), files_changed=files)
    out = replay._files(checkpoint, execution)
    assert out['files_are'] == 'unknown'
    assert out['files_changed'] == list(files)


@pytest.mark.parametrize('seed, imported', [('a' * 40, None), (None, 'b' * 40)],
                         ids=['seed-only', 'import-only'])
def test_one_revision_alone_is_not_a_paths_answer(seed, imported):
    """replay.py:140 (`seed_revision is not None and import_revision is not None`, both
    required). A seeded run whose import never recorded a revision has no durable A/M/D
    source, so it falls to the isolation rule and reads as a summary, never 'paths'.
    Replace the `and` with `or` and a half-imported run answers 'paths'."""
    execution = SimpleNamespace(seed_revision=seed, import_revision=imported, isolated=False)
    checkpoint = SimpleNamespace(id=ids.new_id('checkpoint'), execution_id=ids.new_id('execution'),
                                 task_id=ids.new_id('task'), files_changed=('M a.py',))
    assert replay._files(checkpoint, execution)['files_are'] == 'summary'


@pytest.mark.parametrize('machine, state, answer', [
    ('execution', 'ABANDONED', 'NONE'),
    ('task', 'SKIPPED', 'NONE'),
    ('architecture', 'UNKNOWN', 'UNKNOWN'),
    ('architecture', 'CONSISTENT', 'RECORDED'),
    ('knowledge_item', 'SUPERSEDED', 'RECORDED'),
    ('knowledge_item', 'RETRACTED', 'RECONCILED'),
], ids=['abandoned-execution', 'skipped-task', 'architecture-unknown',
        'architecture-consistent', 'superseded-knowledge', 'retracted-knowledge'])
def test_the_category_table_reads_each_row_as_written(machine, state, answer):
    """replay.py:16-38 (`_CATEGORY`, built from `CATEGORIES`): the rows that name NONE
    (a skipped task, an abandoned execution), the architecture pair that splits UNKNOWN
    from RECORDED, and the knowledge_item rows that split RECORDED from RECONCILED. A
    swapped or merged row changes what the replay certifies, so each is pinned here."""
    assert replay.category(machine, state) == answer
