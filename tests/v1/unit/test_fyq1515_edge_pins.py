"""fyq1515 (triage-qwen-T-2735-2737, card C6): the task and mission edge sets are
pinned exactly, and every task edge that no code fires is kept on purpose, with a
reason.

Owner decision Q205 (option A): the task edge PENDING -> SKIPPED stays, because
work.py:54 and replay.py:29 read the SKIPPED state. Nothing fires it in V1 yet.
"""

import importlib.util
import pathlib

import pytest

from archeus.core.domain import states

ROOT = pathlib.Path(__file__).resolve().parents[3]

#: task edges that no code fires in V1, kept on purpose; each one says why
UNFIRED_TASK_EDGES = {
    ('PENDING', 'SKIPPED', 'skip'):
        'kept (owner Q205, option A): work.py:54 and replay.py:29 read SKIPPED',
    ('RUNNING', 'PAUSED', 'pause'):
        'kept, unused in V1 (D7): a task is not paused on its own',
    ('PAUSED', 'READY', 'resume'):
        'kept with pause, unused in V1 (D7)',
    ('PENDING', 'CANCELLED', 'cancel'):
        'kept: V1 cancels a mission, not its tasks; no task-level cancel fires yet',
    ('READY', 'CANCELLED', 'cancel'):
        'kept: V1 cancels a mission, not its tasks; no task-level cancel fires yet',
    ('BLOCKED', 'CANCELLED', 'cancel'):
        'kept: V1 cancels a mission, not its tasks; no task-level cancel fires yet',
    ('PAUSED', 'CANCELLED', 'cancel'):
        'kept: V1 cancels a mission, not its tasks; no task-level cancel fires yet',
}

TASK = {
    ('AWAITING_APPROVAL', 'BLOCKED', 'rejected'),
    ('AWAITING_APPROVAL', 'READY', 'approved'),
    ('BLOCKED', 'CANCELLED', 'cancel'),
    ('BLOCKED', 'READY', 'unblock'),
    ('PAUSED', 'CANCELLED', 'cancel'),
    ('PAUSED', 'READY', 'resume'),
    ('PENDING', 'CANCELLED', 'cancel'),
    ('PENDING', 'READY', 'deps_satisfied'),
    ('PENDING', 'SKIPPED', 'skip'),
    ('READY', 'CANCELLED', 'cancel'),
    ('READY', 'ROUTING', 'dispatch'),
    ('ROUTING', 'AWAITING_APPROVAL', 'route_needs_approval'),
    ('ROUTING', 'BLOCKED', 'no_eligible_resource'),
    ('ROUTING', 'RUNNING', 'routed'),
    ('RUNNING', 'FAILED', 'execution_failed_final'),
    ('RUNNING', 'PAUSED', 'pause'),
    ('RUNNING', 'READY', 'execution_failed_retry'),
    ('RUNNING', 'VERIFYING', 'execution_succeeded'),
    ('VERIFYING', 'FAILED', 'checks_failed_final'),
    ('VERIFYING', 'READY', 'checks_failed_retry'),
    ('VERIFYING', 'SUCCEEDED', 'checks_passed'),
}

MISSION = {
    ('APPROVAL_REQUIRED', 'APPROVED', 'approve'),
    ('APPROVAL_REQUIRED', 'CANCELLED', 'reject'),
    ('APPROVAL_REQUIRED', 'PLANNING', 'request_changes'),
    ('APPROVED', 'EXECUTING', 'dispatch'),
    ('BLOCKED', 'CANCELLED', 'cancel'),
    ('BLOCKED', 'RESUMED', 'unblock'),
    ('CONTEXT_GATHERING', 'REASONING', 'context_ready'),
    ('CREATED', 'CANCELLED', 'cancel'),
    ('CREATED', 'UNDERSTANDING', 'start'),
    ('EXECUTING', 'BLOCKED', 'block'),
    ('EXECUTING', 'FAILED', 'unrecoverable'),
    ('EXECUTING', 'PAUSED', 'pause'),
    ('EXECUTING', 'REPLANNING', 'task_failed_retryable'),
    ('EXECUTING', 'VERIFYING', 'all_tasks_done'),
    ('FAILED', 'CANCELLED', 'cancel'),
    ('FAILED', 'REPLANNING', 'replan'),
    ('PAUSED', 'CANCELLED', 'cancel'),
    ('PAUSED', 'RESUMED', 'resume'),
    ('PLANNING', 'APPROVAL_REQUIRED', 'plan_needs_approval'),
    ('PLANNING', 'APPROVED', 'plan_auto_approved'),
    ('PLANNING', 'CANCELLED', 'cancel'),
    ('REASONING', 'BLOCKED', 'challenge_raised'),
    ('REASONING', 'BLOCKED', 'plan_denied'),
    ('REASONING', 'PLANNING', 'reasoned'),
    ('REPLANNING', 'APPROVAL_REQUIRED', 'plan_needs_approval'),
    ('REPLANNING', 'APPROVED', 'plan_auto_approved'),
    ('REPLANNING', 'BLOCKED', 'replan_budget_exhausted'),
    ('RESUMED', 'EXECUTING', 'redispatch'),
    ('RESUMED', 'UNDERSTANDING', 'redispatch_before_plan'),
    ('REVIEWING', 'COMPLETED', 'accepted'),
    ('REVIEWING', 'REPLANNING', 'changes_requested'),
    ('UNDERSTANDING', 'CONTEXT_GATHERING', 'understood'),
    ('VERIFYING', 'BLOCKED', 'awaiting_human_acceptance'),
    ('VERIFYING', 'REPLANNING', 'verification_failed'),
    ('VERIFYING', 'REVIEWING', 'verified'),
}


def _triggered(machine):
    return {(a, b, t) for a, b, t, _g in states.edges(machine) if t}


def test_the_task_edge_set_is_exact():
    assert _triggered('task') == TASK


def test_the_mission_edge_set_is_exact():
    assert _triggered('mission') == MISSION


def test_every_unfired_task_edge_is_kept_with_a_reason():
    assert set(UNFIRED_TASK_EDGES) <= _triggered('task')
    assert all(reason.strip() for reason in UNFIRED_TASK_EDGES.values())


def test_the_skip_edge_is_the_one_kept_by_owner_decision():
    assert ('PENDING', 'SKIPPED', 'skip') in _triggered('task')
    assert 'kept (owner Q205' in UNFIRED_TASK_EDGES[('PENDING', 'SKIPPED', 'skip')]


def test_gen_ui_check_passes_on_this_tree():
    """CI does not run `gen_ui.py --check`; this test runs it so a stale generated
    file or a state with no presentation class fails the suite."""
    spec = importlib.util.spec_from_file_location('gen_ui', ROOT / 'tools' / 'gen_ui.py')
    gen_ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen_ui)
    assert gen_ui.main(['--check']) == 0
