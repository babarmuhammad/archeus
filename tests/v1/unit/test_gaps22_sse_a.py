"""T-1711: gap probes for archeus/api/sse.py framing and the subscription filter.

Probes (file: archeus/api/sse.py):
 1. :73-77 newlines, CR and U+2028 inside the data fields never split the frame
 2. :77    a newline inside the event type must not open a second event (strict xfail)
 3. :77    a CR inside the event type must not end a line of the frame (strict xfail)
 4. :31-42 narrowing keeps the listed projects and project-less events, and the type prefixes
 5. :61-70 empty filters keep everything

Pure functions only: frame() and narrowing() take plain event objects, so no socket,
thread or outbox is involved and the file is platform neutral.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.api import sse


def _event(type_='run.started', id_='ws-1', project='p1', seq=7, workspace='w1'):
    return SimpleNamespace(seq=seq, type=type_,
                           subject=SimpleNamespace(kind='run', id=id_),
                           workspace=workspace, project=project)


def _lines(raw):
    assert raw.endswith('\n\n')
    return raw[:-2].split('\n')


def test_newlines_cr_and_line_separators_in_the_data_fields_stay_inside_one_data_line():
    raw = sse.frame(_event(id_='a\nb\r\n c', workspace='w\n\nevent: evil',
                           project='p\r', seq=12)).decode('utf-8')
    assert raw.isascii()
    lines = _lines(raw)
    assert len(lines) == 3
    assert lines[0] == 'id: 12'
    assert lines[1] == 'event: run.started'
    assert lines[2].startswith('data: ')
    assert json.loads(lines[2][len('data: '):]) == {
        'subject': {'kind': 'run', 'id': 'a\nb\r\n c'},
        'scope': {'workspace': 'w\n\nevent: evil', 'project': 'p\r'},
    }


@pytest.mark.xfail(strict=True, reason="archeus/api/sse.py:77 the event type is written raw, "
                   "so a newline in it opens a second event")
def test_a_newline_in_the_event_type_cannot_open_a_second_event():
    raw = sse.frame(_event(type_='run.done\n\nid: 9\nevent: run.evil')).decode('utf-8')
    assert raw.count('\n\n') == 1
    assert 'event: run.evil' not in _lines(raw)


@pytest.mark.xfail(strict=True, reason="archeus/api/sse.py:77 the event type is written raw, "
                   "so a CR in it ends a line and injects a field")
def test_a_carriage_return_in_the_event_type_cannot_end_a_line_of_the_frame():
    raw = sse.frame(_event(type_='run.done\r\revent: run.evil')).decode('utf-8')
    assert '\r' not in raw


def test_narrowing_keeps_listed_projects_and_project_less_events_only():
    keep = sse.narrowing(projects=('p1',))
    assert keep(_event(project='p1'))
    assert keep(_event(project=None))
    assert not keep(_event(project='p2'))


def test_narrowing_by_type_prefix_drops_other_types_in_a_listed_project():
    keep = sse.narrowing(projects=('p1',), types=('run.', 'device.stream_'))
    assert keep(_event(type_='run.done', project='p1'))
    assert keep(_event(type_='device.stream_opened', project='p1'))
    assert not keep(_event(type_='mission.started', project='p1'))
    assert not keep(_event(type_='run.done', project='p2'))


def test_empty_filters_keep_every_event():
    keep = sse.narrowing()
    assert keep(_event(type_='anything', project='p9'))
    assert keep(_event(type_='run.done', project=None))
