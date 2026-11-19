"""r52 hunt J: strict xfail probes for archeus/api defects (pure functions, no socket).

Probe 1 (archeus/api/sse.py narrowing, reached from routes.events_stream): a blank
`?project=` query value is kept by parse_qs(keep_blank_values=True) and becomes a
project filter of {''}, so every event with a project is dropped. The docstring
says an empty filter means everything.
"""

from types import SimpleNamespace

import pytest

from archeus.api import sse


def _event(type_='run.started', project='p1'):
    return SimpleNamespace(seq=7, type=type_,
                           subject=SimpleNamespace(kind='run', id='ws-1'),
                           workspace='w1', project=project)


@pytest.mark.xfail(strict=True, reason='a blank project query value narrows the stream to '
                   'project-less events; sse.narrowing treats an empty string as a project id')
def test_blank_project_filter_keeps_every_project():
    keep = sse.narrowing(projects=[''])
    assert keep(_event(project='p1'))
