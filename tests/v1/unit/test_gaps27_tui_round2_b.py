"""T-2032 (P20, TUI round 2): edge probes for `archeus/cli/tui/` that the earlier
probes do not pin. Wrong-type and non-finite values from Core in `present.py`, a
frame whose data is not an object in `sync.py`, and SSE field lines the spec
allows but `client.py` drops or refuses. Each real defect is a strict xfail that
fails on the source line named in its reason.

Pure functions, plus one in-memory response for `Core._open` and a halt object
for `Stream.run`, driven on the test thread. No socket, no sleep, no terminal,
no Core.
"""

import io
import queue

import pytest

from archeus.cli.tui import client as C
from archeus.cli.tui import present as P
from archeus.cli.tui import sync as S


class _Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _frames(body):
    core = C.Core(1, 'tok')
    core._open = lambda *_a, **_k: _Resp(body)
    return [f for f in core.events() if f['event'] != C.OPENED]


class _Halt:
    """Stops `Stream.run` after *n* waits and records each wait's delay."""

    def __init__(self, n):
        self.n, self.waited = n, []

    def is_set(self):
        return len(self.waited) >= self.n

    def set(self):
        pass

    def wait(self, delay):
        self.waited.append(delay)


class _Down:
    def events(self, _last):
        raise OSError('core down')
        yield


def test_the_reconnect_backoff_doubles_from_a_quarter_second_and_stops_at_eight():
    halt = _Halt(7)
    s = C.Stream(_Down(), queue.Queue())
    s._halt = halt
    s.run()
    assert halt.waited == [0.25, 0.5, 1, 2, 4, 8, 8]


def test_a_well_formed_frame_is_read_with_its_id_event_and_data():
    assert _frames(b'id: 7\nevent: mission.created\ndata: {"x": 1}\n\n') == [
        {'id': 7, 'event': 'mission.created', 'data': {'x': 1}}]


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/client.py:212 events() splits each "
                   "line on ': ' only, so 'id:7' and 'data:{...}' (legal SSE, no space) are "
                   "dropped: the frame arrives with no id and no data")
def test_an_sse_field_written_without_a_space_after_its_colon_is_still_read():
    assert _frames(b'id:7\ndata:{"x":1}\n\n') == [
        {'id': 7, 'event': 'message', 'data': {'x': 1}}]


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/client.py:219 each data: line is "
                   "json-parsed on its own, so a JSON value split over two data lines (legal "
                   "SSE, joined with a newline) raises JSONDecodeError")
def test_a_json_value_split_over_two_data_lines_is_one_frame():
    assert _frames(b'id: 8\ndata: {"x":\ndata: 1}\n\n') == [
        {'id': 8, 'event': 'message', 'data': {'x': 1}}]


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:23 present() looks the "
                   "state up in a dict, so a list or dict state from Core raises TypeError "
                   "instead of showing as an unknown neutral state")
def test_a_list_state_from_core_is_shown_as_an_unknown_neutral_state():
    assert P.present('mission', ['RUNNING'])['cls'] == 'neutral'


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:140 explain_state calls "
                   ".lower() on the label of a null execution state, so a null state from "
                   "Core raises AttributeError instead of the reason being explained")
def test_a_null_execution_state_still_explains_its_stop_reason():
    rows = P.explain_state({'mission': {'state': 'EXECUTING'},
                            'execution': {'state': None, 'stop_reason': 'x'}})
    assert any(r['source'] == 'execution' for r in rows)


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:219 the token count goes "
                   "through '{:,}'.format with no finite-number check, so a NaN count reads "
                   "'nan tokens' on the consumption line")
def test_a_nan_token_count_is_not_drawn_as_a_number():
    led = {'tokens_today': float('nan'), 'cost_today': 0.5, 'running': 0,
           'complete': {'tokens': True, 'cost': True}}
    assert 'nan' not in P.consumption_text(led)


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:219 a string token count "
                   "goes through '{:,}'.format and raises ValueError instead of the count "
                   "being shown as unknown")
def test_a_string_token_count_from_core_does_not_crash_the_consumption_line():
    led = {'tokens_today': '12', 'cost_today': 0.5, 'running': 0,
           'complete': {'tokens': True, 'cost': True}}
    assert isinstance(P.consumption_text(led), str)


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/sync.py:178 stale_by reads .get on "
                   "the frame's data without checking it is an object, so a frame whose data "
                   "is a number raises AttributeError and stops the TUI's event pump")
def test_a_frame_whose_data_is_not_an_object_makes_nothing_stale():
    assert S.stale_by({'event': 'x', 'data': 5})('/v1/missions') is False


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/sync.py:169 _compile passes a numeric "
                   "subject id to re.escape, which raises TypeError; Core's id is a string, "
                   "so a number is wrong-type data that must not stop the pump")
def test_a_numeric_subject_id_does_not_crash_the_invalidation_predicate():
    pred = S.stale_by({'event': 'x', 'data': {'subject': {'kind': 'mission', 'id': 5}}})
    assert pred('/v1/missions/5') in (True, False)


def test_a_subject_kind_with_no_rule_makes_no_read_stale():
    pred = S.stale_by({'event': 'x', 'data': {'subject': {'kind': 'nope', 'id': '1'}}})
    assert pred('/v1/missions') is False


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:85 status_line formats a "
                   "running task's title with %s, so a null title is drawn as the word None")
def test_a_null_running_task_title_is_not_drawn_as_the_word_none():
    line = P.status_line({'state': 'EXECUTING',
                          'tasks': [{'state': 'RUNNING', 'title': None},
                                    {'state': 'SUCCEEDED'}]})
    assert 'None' not in line
