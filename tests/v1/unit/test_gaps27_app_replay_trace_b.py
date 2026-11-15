"""T-2059 probes (P20 round 2) for `archeus/core/application/replay.py`, `trace.py`,
`live.py` and the checkpoint, pressure and redaction code they read.

Pins (no mark) cover the bounds a reader depends on: the newest executions and
lessons caps, the lane pairing, the checkpoint file cap, the cursor grammar. Strict
xfails are the defects: a wrong-type payload that raises AttributeError, a secret
split by a control sequence whose tail survives redaction, NaN and inf and negative
and non-finite-window pressure numbers, a lane key or text of the wrong type that
crashes the trace, and a handoff cycle that never ends the chain walk.

Fake conn and monkeypatched module seams only: no database, no clock, no subprocess,
nothing platform-specific.
"""

import math
from types import SimpleNamespace as NS

import pytest

from archeus.api import routes
from archeus.core.application import live, replay, trace
from archeus.core.domain import ids
from archeus.core.execution import checkpoint, pressure
from archeus.core.sessions import render
from archeus.infra.eventlog import outbox
from archeus.infra.eventlog.outbox import CursorExpired


class _Rows:
    """Canned rows for a `conn.execute` that returns the same rows for any SQL."""

    def __init__(self, rows_):
        self.rows = rows_

    def execute(self, sql, args=()):
        return _Result(self.rows)


class _Result(list):
    def fetchone(self):
        return self[0] if self else None


class _Db:
    """Event-log stub: floor and head come from `MIN(seq)` and `sqlite_sequence`."""

    def __init__(self, low, head):
        self.low, self.high = low, head

    def execute(self, sql, args=()):
        if 'MIN(seq)' in sql:
            return NS(fetchone=lambda: (self.low,))
        if 'sqlite_sequence' in sql:
            return NS(fetchone=lambda: (self.high,))
        return _Result([])


def _event(payload, seq=3):
    return {'payload': payload, 'actor_kind': 'system',
            'actor_id': ids.new_id('principal'), 'seq': seq}


class _OneRow:
    def __init__(self, row):
        self.row = row

    def execute(self, sql, args=()):
        return NS(fetchone=lambda: self.row)


def _ent():
    return NS(id=ids.new_id('execution'))


# ── replay: event payloads ───────────────────────────────────────────────

def test_a_retained_state_change_that_is_not_a_declared_edge_settles_nothing():
    row = _event('{"from": "ENDED_OK", "to": "ENDED_OK", "trigger": "x"}')
    rec = replay._record(_OneRow(row), _ent(), 'execution', 'ENDED_OK', None)
    assert (rec['answer'], rec['settled_by'], rec['settlement_seq']) == ('RECORDED', 'unknown', None)
    assert rec['settlement_reason'] == 'no_retained_transition'


@pytest.mark.xfail(strict=True, reason="replay.py:112-113 a valid JSON payload that is not an "
                   "object (list, null, string, number) raises AttributeError from payload.get, "
                   "not the ValueError a corrupt payload raises (pinned by "
                   "test_gaps_core_application_replay.py)")
@pytest.mark.parametrize('payload', ['[]', 'null', '"x"', '5'])
def test_a_non_object_payload_is_refused_as_a_value_error(payload):
    with pytest.raises(ValueError):
        replay._record(_OneRow(_event(payload)), _ent(), 'execution', 'ENDED_OK', None)


def test_a_lost_execution_is_never_settled_by_an_event_even_one_that_matches():
    row = _event('{"from": "EXECUTING", "to": "LOST", "trigger": "reconciled_kill"}')
    rec = replay._record(_OneRow(row), _ent(), 'execution', 'LOST', 7)
    assert (rec['settled_by'], rec['settlement_seq']) == ('unknown', None)
    assert rec['settlement_reason'] == 'unsettled_lost_awaiting_core_sweep'


# ── replay: checkpoint file lists ────────────────────────────────────────

def _cp(files):
    return NS(files_changed=files, id='cp1', execution_id='exe1', task_id='tsk1')


def test_a_checkpoint_left_out_count_is_read_and_removed_from_the_paths():
    got = replay._files(_cp(['a.py', 'b.py', '… and 12 more']), None)
    assert got['files_changed'] == ['a.py', 'b.py']
    assert got['left_out'] == 12
    assert got['files_are'] == 'unknown'


def test_a_checkpoint_with_only_the_left_out_marker_lists_no_files():
    got = replay._files(_cp(['… and 4 more']), None)
    assert (got['files_changed'], got['left_out'], got['files_are']) == ([], 4, 'unknown')


@pytest.mark.parametrize('bad', [['a.py', 3], ['a.py', '(not measured: 40 KB)']])
def test_a_list_holding_a_non_path_entry_is_unknown_as_a_whole(bad):
    assert replay._files(_cp(bad), NS(seed_revision='r', import_revision='i',
                                      isolated=False))['files_are'] == 'unknown'


# ── trace: lanes ────────────────────────────────────────────────────────

def test_a_call_and_its_result_point_at_each_other_in_the_main_lane():
    out = trace.lanes([{'type': 'tool', 'id': 't1', 'name': 'Read'},
                       {'type': 'tool_result', 'tool_use_id': 't1', 'is_error': 1}])
    assert [l['lane'] for l in out] == [trace.MAIN]
    call, result = out[0]['steps']
    assert (call['result'], result['call'], result['is_error']) == (1, 0, True)
    assert out[0]['from'] is None


def test_a_sidechain_lane_names_the_call_that_spawned_it_or_none_when_unread():
    out = trace.lanes([{'type': 'tool', 'id': 'sub1', 'name': 'Agent'},
                       {'type': 'assistant', 'lane': 'sub1', 'text': 'hi'},
                       {'type': 'assistant', 'lane': 'orphan', 'text': 'yo'}])
    by = {l['lane']: l for l in out}
    assert by['sub1']['from'] == 0
    assert by['orphan']['from'] is None


def test_a_tool_result_for_an_unseen_call_has_no_call_link_and_no_crash():
    out = trace.lanes([{'type': 'tool_result', 'tool_use_id': 'nope'}])
    assert out[0]['steps'][0].get('call') is None


def test_assistant_text_is_cut_to_the_read_limit():
    out = trace.lanes([{'type': 'assistant', 'text': 'x' * 900}])
    assert len(out[0]['steps'][0]['text']) == trace._TEXT


def test_an_event_of_another_type_is_not_a_step():
    assert trace.lanes([{'type': 'system', 'text': 'boot'}]) == []


@pytest.mark.xfail(strict=True, reason="trace.py:43 the `text` field is sliced as given: an "
                   "assistant event whose text is not a string (an int) raises TypeError and "
                   "fails the whole trace read")
def test_non_string_assistant_text_is_read_as_text_not_a_crash():
    out = trace.lanes([{'type': 'assistant', 'text': 5}])
    assert isinstance(out[0]['steps'][0]['text'], str)


@pytest.mark.xfail(strict=True, reason="trace.py:47-53 `lane` and `id`/`tool_use_id` are used as "
                   "dict keys as given: an unhashable value (a list) raises TypeError")
@pytest.mark.parametrize('event', [
    {'type': 'assistant', 'lane': ['a'], 'text': 'x'},
    {'type': 'tool', 'id': ['a'], 'name': 'Read'},
])
def test_an_unhashable_lane_or_call_id_does_not_crash_the_lanes(event):
    trace.lanes([event])


# ── trace: bounded reads ─────────────────────────────────────────────────

def _trace_world(monkeypatch, n_execs):
    execs = [NS(id='exe_%04d' % i, task_id='tsk', state='ENDED_OK', attempt=1,
                route_decision_id=None, policy_decision_id=None, harness_id='h', pid=None)
             for i in range(n_execs)]
    monkeypatch.setattr(trace, '_homes', lambda conn, homes: None)
    monkeypatch.setattr(trace.attention, 'timeline',
                        lambda conn, mid, limit, homes: {'events': [], 'next_before': None})
    monkeypatch.setattr(trace.rows, 'where', lambda conn, cls, **kw: [NS(entity=e) for e in execs])
    monkeypatch.setattr(trace.output, 'read',
                        lambda e, adapter: {'events': [], 'available': False, 'truncated': False})
    monkeypatch.setattr(trace, 'public_output', lambda out, homes: out)
    monkeypatch.setattr(trace.executions, 'checkpoints', lambda conn, eid, homes=None: [])
    monkeypatch.setattr(trace, 'list_policy_decisions', lambda *a, **k: [])
    monkeypatch.setattr(trace, 'route_decisions', lambda *a, **k: [])
    monkeypatch.setattr(trace, 'lessons', lambda conn, mid: ([], False))


@pytest.mark.parametrize('n, kept, truncated', [(0, 0, False), (50, 50, False), (51, 50, True)])
def test_the_trace_reads_the_newest_fifty_executions_and_says_when_it_cut(monkeypatch, n, kept,
                                                                        truncated):
    _trace_world(monkeypatch, n)
    got = trace.trace(_Rows([]), 'msn_x', NS(get=lambda h: None, ids=lambda: []))
    assert len(got['executions']) == kept
    assert got['executions_truncated'] is truncated
    if n > trace.MAX_EXECUTIONS:
        assert got['executions'][0]['id'] == 'exe_%04d' % (n - trace.MAX_EXECUTIONS)
        assert got['executions'][-1]['id'] == 'exe_%04d' % (n - 1)


def _lesson(i, body):
    return {'src_id': 'kin_%06d' % i, 'body': body}


def test_lessons_stop_at_the_cap_and_say_more_exists(monkeypatch):
    rows_ = [_lesson(i, '{}') for i in range(trace.LESSONS_MAX + 1)]
    found, more = trace.lessons(_Rows(rows_), 'msn_x')
    assert len(found) == trace.LESSONS_MAX and more is True


def test_exactly_the_cap_of_lessons_is_not_reported_as_more():
    rows_ = [_lesson(i, '{}') for i in range(trace.LESSONS_MAX)]
    found, more = trace.lessons(_Rows(rows_), 'msn_x')
    assert len(found) == trace.LESSONS_MAX and more is False


def test_expired_and_unreadable_lessons_are_skipped_not_fatal():
    rows_ = [_lesson(1, '{"valid_until": "2026-01-01"}'), _lesson(2, 'not json'),
             _lesson(3, '[]'), _lesson(4, '{"title": "keep"}'), _lesson(4, '{"title": "dup"}')]
    found, more = trace.lessons(_Rows(rows_), 'msn_x')
    assert found == ['kin_000004'] and more is False


def test_the_scan_cap_stops_the_lesson_read_and_says_so_even_with_no_lesson_found():
    rows_ = [_lesson(i, '{"valid_until": "x"}') for i in range(trace.LESSONS_SCAN_MAX)]
    rows_.append(_lesson(10_000, '{}'))
    assert trace.lessons(_Rows(rows_), 'msn_x') == ([], True)


# ── live: handoff chain ──────────────────────────────────────────────────

def test_a_chain_walk_follows_each_handoff_link_nearest_first(monkeypatch):
    a, b, c = (ids.new_id('execution') for _ in range(3))
    store = {a: NS(id=a, handoff_from=b), b: NS(id=b, handoff_from=c), c: NS(id=c, handoff_from=None)}
    monkeypatch.setattr(live.rows, 'get', lambda conn, cls, i: NS(entity=store[i]))
    assert [e.id for e in live.chain(None, store[a])] == [b, c]


def test_a_handoff_of_nothing_has_no_chain_and_no_reason():
    e = NS(handoff_from=None)
    assert live.handoff_of(None, e) == {'from': None, 'count': 0, 'reason': None}


@pytest.mark.xfail(strict=True, reason="live.py:47-50 chain() follows handoff_from with no visited "
                   "set: a cycle in corrupt rows (A continues B, B continues A) never ends the walk")
def test_a_cycle_in_the_handoff_links_ends_the_chain_walk(monkeypatch):
    a, b = ids.new_id('execution'), ids.new_id('execution')
    store = {a: NS(id=a, handoff_from=b), b: NS(id=b, handoff_from=a)}
    calls = []

    def get(conn, cls, i):
        calls.append(i)
        if len(calls) > 50:
            raise RuntimeError('chain did not end after 50 reads')
        return NS(entity=store[i])
    monkeypatch.setattr(live.rows, 'get', get)
    assert [e.id for e in live.chain(None, store[a])] == [b, a]


# ── checkpoint: over the cap ─────────────────────────────────────────────

def test_a_checkpoint_with_more_files_than_the_cap_keeps_thirty_and_counts_the_rest():
    files = ['f%03d.py' % i for i in range(500)]
    got = checkpoint._files_changed({'files_changed': files, 'files_changed_total': 500}, None)
    assert len(got) == checkpoint.MAX_ITEMS
    assert got[-1] == checkpoint.MORE % (500 - (checkpoint.MAX_ITEMS - 1))


@pytest.mark.parametrize('total, expect_more', [(30, False), (31, True)])
def test_the_files_marker_appears_only_when_something_is_left_out(total, expect_more):
    files = ['f%02d.py' % i for i in range(total)]
    got = checkpoint._files_changed({'files_changed': files, 'files_changed_total': total}, None)
    assert (any('more' in g for g in got)) is expect_more


def test_a_checkpoint_item_is_cut_to_300_characters():
    got = checkpoint._clip(['x' * 900], NS(patterns=(), _key_rx=None))
    assert len(got[0]) == 300


# ── checkpoint text: secrets and control sequences ───────────────────────

_SPLIT = 'ghp_ABCDEFGH\x1b[0mIJKLMNOPQRSTUVWXYZ0123456789abcdef'


@pytest.mark.xfail(strict=True, reason="sessions/render.py:24-25 _cap redacts before it strips "
                   "control sequences, so an escape inside a token splits it: the redactor sees "
                   "a whole token head, and the tail after the escape survives in the artifact")
def test_a_token_split_by_a_control_sequence_leaves_no_tail_in_the_rendering():
    out = render._cap(_SPLIT, render.CHECKPOINT_CAP)
    assert 'IJKLMNOPQRSTUVWXYZ0123456789abcdef' not in out


@pytest.mark.xfail(strict=True, reason="checkpoint.py:60 _clip (the stored row) redacts before cutting "
                   "but never strips control sequences: the same split token keeps its tail in "
                   "the checkpoint row")
def test_a_token_split_by_a_control_sequence_leaves_no_tail_in_the_stored_row():
    got = checkpoint._clip([_SPLIT], None)
    assert 'IJKLMNOPQRSTUVWXYZ0123456789abcdef' not in got[0]


def test_a_whole_token_in_a_checkpoint_item_is_redacted():
    token = 'ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    got = checkpoint._clip(['deploy with ' + token], None)
    assert token not in got[0] and '[redacted]' in got[0]


def test_control_characters_are_removed_from_the_rendering():
    out = render._cap('a\x00b\x07c\x1b[31mred\x1b[0m', render.CHECKPOINT_CAP)
    assert '\x00' not in out and '\x07' not in out and '\x1b' not in out


# ── pressure: numbers ────────────────────────────────────────────────────

def test_a_usage_report_without_an_input_figure_keeps_the_earlier_basis():
    prev = {'used_tokens': 10, 'window': 100, 'window_source': 'offer',
            'usage_source': 'harness_reported', 'at_seq': 1, 'signal': 'none', 'signal_seq': None}
    assert pressure.reported({'input_tokens': None, 'output_tokens': 9}, 100, 'offer', 2, prev) \
        == (prev, None)


def test_string_and_bool_figures_are_not_counted_as_tokens():
    assert pressure.reported({'input_tokens': '500', 'cache_read_input_tokens': True},
                             1000, 'offer', 3) == (None, None)


def test_a_zero_window_is_unknown_pressure_not_a_division():
    basis, got = pressure.reported({'input_tokens': 500}, 0, 'none', 3)
    assert got is None and basis['window'] is None


@pytest.mark.xfail(strict=True, reason="pressure.py:27 reported int(sum(got)) raises on NaN and inf "
                   "(a usage figure json.loads admits) instead of leaving the reading unmeasured; "
                   "manager.py _pressure would fail the output read")
@pytest.mark.parametrize('figure', [float('nan'), float('inf')])
def test_a_non_finite_usage_figure_is_unmeasured_not_a_crash(figure):
    basis, got = pressure.reported({'input_tokens': figure}, 1000, 'offer', 3)
    assert got is None


@pytest.mark.xfail(strict=True, reason="pressure.py:reported accepts a negative usage figure as a "
                   "measured reading (used_tokens -500, pressure -0.5); a token count is never "
                   "negative")
def test_a_negative_usage_figure_is_not_a_measured_reading():
    basis, got = pressure.reported({'input_tokens': -500}, 1000, 'offer', 3)
    assert got is None or got >= 0


@pytest.mark.xfail(strict=True, reason="pressure.py:32 reported takes the window as given: NaN, inf "
                   "and negative windows are kept as a measured window (pressure NaN, 0.0 or "
                   "negative; quality 'reported') instead of unknown")
@pytest.mark.parametrize('window', [float('nan'), float('inf'), -1000])
def test_a_window_that_is_not_a_positive_finite_size_is_unknown(window):
    basis, got = pressure.reported({'input_tokens': 500}, window, 'offer', 3)
    assert got is None
    assert pressure.quality(basis, 0) == 'unavailable'


def test_a_measured_reading_has_its_quality_and_remaining_from_the_record():
    e = NS(context=None, stream_offset=0, pressure=None)
    view = pressure.view(e)
    assert (view['quality'], view['remaining'], view['summary']) == (
        'unavailable', None, 'context not measured by this harness')


def test_a_stale_reading_is_marked_stale_by_offset_alone():
    basis, _ = pressure.reported({'input_tokens': 500}, 1000, 'offer', 3)
    assert pressure.quality(basis, 4) == 'stale'
    assert pressure.quality(basis, 3) == 'reported'


def test_the_handoff_reason_names_the_threshold_and_the_basis():
    assert 'reached 0.75' in pressure.reason({'used_tokens': 800, 'window': 1000,
                                              'window_source': 'offer',
                                              'usage_source': 'harness_reported'}, 0.8)


# ── live cursors: the stream's Last-Event-ID grammar and the event log's bounds ──

@pytest.mark.parametrize('raw', ['0', '7', '1' * 18])
def test_a_cursor_of_plain_digits_is_read_as_an_int(raw):
    assert routes._cursor(raw, 'cursor') == int(raw)


@pytest.mark.parametrize('raw', ['-1', 'abc', '', ' 5', '5\n', '1' * 19, '1.5', '٣'])
def test_a_cursor_that_is_not_plain_digits_is_refused(raw):
    with pytest.raises(Exception) as got:
        routes._cursor(raw, 'cursor')
    assert type(got.value).__name__ == 'Invalid'


@pytest.mark.parametrize('cursor', [-1, True, 1.0, '3'])
def test_the_event_log_refuses_a_cursor_that_is_not_a_non_negative_int(cursor):
    with pytest.raises(ValueError):
        outbox.events_after(_Db(1, 9), cursor)


def test_a_cursor_past_the_head_is_expired_not_empty():
    with pytest.raises(CursorExpired) as got:
        outbox.events_after(_Db(1, 9), 10)
    assert got.value.reason == 'ahead'


def test_a_cursor_below_the_floor_is_pruned_not_empty():
    with pytest.raises(CursorExpired) as got:
        outbox.events_after(_Db(5, 9), 2)
    assert got.value.reason == 'pruned'


def test_a_cursor_at_the_head_reads_nothing_new():
    assert outbox.events_after(_Db(1, 9), 9) == []
