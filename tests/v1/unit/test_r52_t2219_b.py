"""T-2219 (Qwen defect hunt on archeus/cli): strict xfail probes for findings F6-F8.

F6  Work sorts missions on m['updated_at'] with a bare key (screens.py work()).
F7  The stream frame has no byte budget: data: lines of one frame are held and joined.
F8  Doc.changed reads each digest group's ref blind (screens.py Doc.changed).

Each probe is strict: it must stay red under --runxfail for the stated reason.
"""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from v1.unit.test_gaps27_tui_client_http_b import _Opener, _Resp
from v1.unit.test_gaps_cli_tui_screens import (device_row, make_app, mission_row, open_rows,
                                               render, sync_view)


def _no_updated_at():
    return {k: v for k, v in mission_row('m1').items() if k != 'updated_at'}


@pytest.mark.parametrize('row', [lambda: dict(mission_row('m1'), updated_at=None),
                                 _no_updated_at], ids=['null', 'absent'])
def test_work_skips_a_mission_with_no_updated_at_and_says_so(row):
    # owner decision (Q199): the row is skipped and counted, the screen does not crash
    app, _core = make_app({endpoints.list_missions(): {'missions': [row(), mission_row('m2')]}})
    doc = render(app, SC.work)
    assert len(open_rows(doc, 'mission')) == 1
    assert any('1 rows could not be shown' in ln['text'] for ln in doc.lines)


@pytest.mark.xfail(strict=True, reason='F7: one SSE frame of many data: lines has no byte cap, '
                   'so a 2 000 000-line frame is joined and handed on whole')
def test_a_frame_far_over_the_line_cap_is_dropped_and_the_next_frame_arrives(monkeypatch):
    big = [b'event: big\n', b'data: [0,\n'] + [b'data: 0,\n'] * 2_000_000 + [b'data: 0]\n', b'\n']
    tail = [b'id: 2\n', b'event: y\n', b'data: {}\n', b'\n']
    opener = _Opener(_Resp(lines=big + tail))
    monkeypatch.setattr(C, '_OPENER', opener)
    monkeypatch.setattr(C, '_DEADLINE_OPENER', opener)
    frames = [f for f in C.Core(7337, 'tok_' + 'k' * 32).events() if f['event'] != C.OPENED]
    assert [f['event'] for f in frames] == ['y']


def test_a_digest_group_with_no_ref_is_skipped_not_a_crash():
    app, _core = make_app({endpoints.digest(): {'groups': [{'headline': 'completed'}]}})
    assert SC.Doc(app, 100).changed() == set()


def test_devices_skips_a_client_row_without_presence_and_says_so():
    # owner decision (Q199): a client row the schema requires is skipped and counted
    bad = dict(device_row('dev-bad'))
    del bad['presence']
    app, _core = make_app({endpoints.list_devices(): {'devices': [bad, device_row('dev-ok')]},
                           endpoints.sync(): sync_view(client_id='dev-ok')})
    doc = render(app, SC.devices)
    texts = [ln['text'] for ln in doc.lines]
    assert any('1 rows could not be shown' in t for t in texts)
    assert not any('dev-bad' in t for t in texts)
    assert any('dev-ok' in t for t in texts)
