"""T-1768: branches of `archeus/core/execution/pressure.py` and
`archeus/core/application/attention.py` that the existing unit and integration
tests leave open (test_pressure_units.py, test_gaps_core_execution_pressure.py,
test_gaps13_core_execution_pressure_a.py, test_gaps_core_application_attention.py,
test_fix_attention.py). Every probe names the source lines it leans on.

Pure seams for pressure (no database, no clock). Attention runs on the real
SQLite database on the test's own ARCHEUS_HOME with rows written through the
real writer, every instant fixed, no network and no file outside tmp_path.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import attention
from archeus.core.domain import entities, ids
from archeus.core.execution import pressure as P
from archeus.infra.db import Database
from v1.integration.test_p21_health import _route, put

WS = ids.GLOBAL_WORKSPACE
NOW = '2026-11-01T10:00:00.000Z'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


def test_float_figures_are_summed_then_truncated():
    """pressure.py:23-27 — the INPUT_KEYS figures are accepted as floats, summed
    and truncated with int(); the pressure is the truncated sum over the window."""
    ctx, p = P.reported({'input_tokens': 1000.9, 'cache_creation_input_tokens': 0.4},
                        10000, 'offer', 1)
    assert ctx['used_tokens'] == 1001
    assert p == pytest.approx(0.1001)
    assert P.quality(ctx, 1) == 'reported'


def test_no_record_is_unmeasured_in_words_and_in_quality():
    """pressure.py:46-47 — a missing record is 'unavailable', and pressure.py:64-79
    — describe() of no record says the context was not measured, not zero."""
    assert P.quality(None, 0) == 'unavailable'
    assert P.describe(None) == 'context not measured by this harness'


def test_a_report_with_no_window_clears_the_window_it_inherited():
    """pressure.py:28-32 — a later report that carries no window overwrites the
    window the earlier basis held: window None, window_source 'none', no pressure."""
    prev, _p = P.reported({'input_tokens': 1}, 200000, 'offer', 3)
    ctx, p = P.reported({'input_tokens': 4000}, None, 'offer', 9, prev)
    assert (ctx['window'], ctx['window_source'], ctx['used_tokens'], ctx['at_seq']) \
        == (None, 'none', 4000, 9)
    assert p is None
    assert P.quality(ctx, 9) == 'unavailable'


def test_no_window_is_unavailable_even_past_the_report_offset():
    """pressure.py:50-53 — the unavailable test runs before the stale test, so a
    record with no window is 'unavailable' even when the stream has moved on, and
    `remaining` stays None."""
    ctx, _p = P.reported({'input_tokens': 500}, None, 'offer', 2)
    assert P.quality(ctx, 50) == 'unavailable'
    view = P.view(SimpleNamespace(context=ctx, stream_offset=50, pressure=None))
    assert view['remaining'] is None


def test_an_empty_string_end_state_is_measured_not_unknown():
    """pressure.py:108-112 — only None is 'unmeasurable'; an empty-string end state
    is a measured state, so it is progress unless an earlier link ended in ''."""
    assert P.progressed('', (), [])
    assert not P.progressed('', (), [''])
    assert not P.progressed(None, (), [''])


def test_a_planning_block_is_the_reason_not_the_resource_route(db):
    """attention.py:85-88 — a BLOCKED mission with a planning block that asks a
    question is listed once, under the block's kind and question. The elif at
    attention.py:89 (no_resource from a route) is not reached, so the item carries
    no unblock_at."""
    mid, pid, tid = ids.new_id('mission'), ids.new_id('plan'), ids.new_id('task')
    put(db, entities.Mission(id=mid, workspace_id=WS, title='M', objective='o',
                             state='BLOCKED', held_from='EXECUTING',
                             planning_blocked={'kind': 'call', 'questions': ['Which repo?']}),
        entities.Plan(id=pid, mission_id=mid, plan_version=1, state='APPROVED'),
        entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1', title='T',
                      kind='code_change', state='BLOCKED'))
    _route(db, mid, tid, 'blocked', 'no eligible resource', '2999-01-01T15:00:00.000Z')
    with db.read() as conn:
        got = [i for i in attention.attention(conn, now=NOW)['items'] if i['kind'] == 'mission']
    assert len(got) == 1
    assert (got[0]['reason_code'], got[0]['reason'], 'unblock_at' in got[0]) \
        == ('call', 'Which repo?', False)
