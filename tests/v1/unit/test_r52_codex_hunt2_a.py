"""R52 Codex hunt 2, probes A: three hypotheses from read-only hunts, each a strict xfail
until its owner decision or fix lands. Each names the exception it must fail with, so a
different failure is not mistaken for the reported one.

1. world: a CONSISTENT or DRIFTED repository whose constraint set changed at an unchanged
   HEAD. record_assessment raises IllegalTrigger (world.py, same revision without STALE),
   the worker maps it to LOST_RACE, and runtime repeats the pass at once.
2. cli: `archeus automation list` reads trigger['type'], which a schedule trigger lacks.
3. node: a registry end line whose execution_id is a list is unhashable in unended(), so
   the e-stop without Core aborts before it kills a valid registered process.
"""

import pytest

from archeus.cli import main
from archeus.core.application import lifecycle, world
from archeus.core.domain import ids
from archeus.infra import paths
from archeus.node.local import LocalNode

from .test_gaps6_core_application_world_b import ACTOR, Tx, env, insp, repo  # noqa: F401
from .test_gaps_node_local_a import CREATED, PID, pinned_process_table, seams  # noqa: F401


@pytest.mark.xfail(strict=True, raises=lifecycle.IllegalTrigger, reason=(
    "world.py record_assessment: a constraint set that changed after the last assessment, at "
    "the same revision, raises IllegalTrigger instead of moving the repository through "
    "constraints_changed; the worker then re-runs the pass with changed=True (owner question)"))
def test_a_changed_constraint_set_at_the_same_revision_is_reassessed_without_a_refusal(env):
    env.put('Repository', repo(architecture_state='CONSISTENT', last_inspection_id='ins-old',
                               last_revision='rev-A', evaluated_against='tok-old'))
    env.put('RepositoryInspection', insp('ins-1', state='COMPLETED', rev='rev-A'))
    out = world.record_assessment(Tx(env), actor=ACTOR, repository_id='repo-1',
                                  inspection_id='ins-1', findings=[], evaluated_against='tok-now')
    assert out['changed'] is True


@pytest.mark.xfail(strict=True, raises=KeyError, reason=(
    "cli/main.py automation list reads x['trigger']['type'], which a schedule trigger "
    "{'kind': 'schedule', 'every': '15m'} does not have (matcher.py _schedule)"))
def test_a_schedule_trigger_lists_as_a_row(monkeypatch, capsys):
    monkeypatch.setattr(main, '_running', lambda: {'port': 9})
    answer = {'automations': [{'id': 'au1', 'state': 'ON', 'name': 'nightly',
                               'trigger': {'kind': 'schedule', 'every': '15m'}}],
              'quarantined': []}
    monkeypatch.setattr(main, '_get', lambda info, method, path, body=None, **kw: answer)
    assert main.automation('list', None) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith('au1  ON')


@pytest.mark.xfail(strict=True, raises=TypeError, reason=(
    "node/local.py unended() builds a set of (execution_id, process_seq) from end lines, and "
    "a registry end line whose execution_id is a list is unhashable, so estop_without_core "
    "aborts before it kills a valid registered process"))
def test_a_malformed_end_line_does_not_stop_the_e_stop_from_killing_a_valid_process(seams):
    node = LocalNode()
    eid = ids.new_id('execution')
    node._registry({'op': 'spawn', 'execution_id': eid, 'process_seq': 1, 'pid': PID,
                    'create_time': CREATED, 'argv0': 'fake'})
    with open(paths.processes_registry(), 'a', encoding='utf-8') as handle:
        handle.write('{"op":"end","execution_id":[],"process_seq":1}\n')
    table = seams([CREATED])
    killed, gone = LocalNode.estop_without_core()
    assert [x['execution_id'] for x in killed] == [eid]
    assert table.killed == [(PID, CREATED)]
