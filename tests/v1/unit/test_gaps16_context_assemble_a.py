"""T-1531: meeting candidates in `archeus/core/context/assemble.py` (_meetings at 129-148,
and its two callers in gather at 300 and 315).

The meeting table is a list of fake rows behind a monkeypatched `assemble.rows.where`, notes
come from a dict-backed `artifacts.get` that can raise OSError, and the candidate is the real
`_cand`, so probes read the dict the context layer would store. gather's project and message
branches run with the other collaborators replaced by recorders. No database, no clock.
"""

from types import SimpleNamespace

import pytest

from archeus.core.context import assemble, notes
from archeus.core.domain import entities, ids

HELD = '2026-10-30T09:00:00.000Z'


@pytest.fixture(autouse=True)
def no_private_project(monkeypatch):
    # the fakes here hold no Project rows (fyq1837)
    monkeypatch.setattr('archeus.core.context.assemble._private', lambda conn: set())


def _meeting(id_, project=None, ws='ws', notes=None, held=None, name='Kickoff', version=1,
             created='2026-01-01T00:00:00.000Z'):
    entity = SimpleNamespace(id=id_, name=name, project_id=project, workspace_id=ws,
                             notes_artifact_id=notes, held_at=held)
    return SimpleNamespace(entity=entity, version=version, created_at=created)


@pytest.fixture
def meetings(monkeypatch):
    state = SimpleNamespace(rows=[], notes={})

    def where(conn, cls, **kw):
        assert cls is entities.Meeting and not kw
        return list(state.rows)

    def get(artifact_id):
        value = state.notes[artifact_id]
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(assemble.rows, 'where', where)
    monkeypatch.setattr(notes, 'artifacts', SimpleNamespace(get=get))
    return state


def _run(project_id, workspace_id='ws'):
    out = []
    assemble._meetings(None, workspace_id, project_id, out)
    return out


def test_project_scope_keeps_only_that_projects_meetings(meetings):
    meetings.rows = [_meeting('m1', project='p1'), _meeting('m2', project='p2'),
                     _meeting('m3', project=None)]
    assert [c['ref']['id'] for c in _run('p1')] == ['m1']


def test_workspace_scope_keeps_workspace_and_global_projectless_meetings(meetings):
    meetings.rows = [_meeting('a', ws='ws'), _meeting('b', ws=ids.GLOBAL_WORKSPACE),
                     _meeting('c', ws='other'), _meeting('d', project='p1', ws='ws')]
    assert [c['ref']['id'] for c in _run(None)] == ['a', 'b']


def test_notes_are_empty_when_missing_or_unreadable_or_not_utf8(meetings):
    meetings.notes = {'bad-os': OSError('gone'), 'bytes': b'ok\xff'}
    meetings.rows = [_meeting('none'), _meeting('os', notes='bad-os'),
                     _meeting('bytes', notes='bytes')]
    texts = {c['ref']['id']: c['text'] for c in _run(None)}
    assert texts == {'none': 'Kickoff\n', 'os': 'Kickoff\n', 'bytes': 'Kickoff\n'}


def test_held_date_is_first_ten_chars_or_undated(meetings):
    meetings.rows = [_meeting('dated', held=HELD), _meeting('undated')]
    reasons = {c['ref']['id']: c['reason'] for c in _run(None)}
    assert reasons['dated'] == 'meeting "Kickoff" held 2026-10-30, imported by you'
    assert reasons['undated'] == 'meeting "Kickoff" undated, imported by you'


def test_candidate_shape(meetings):
    meetings.notes = {'art': b'agenda'}
    meetings.rows = [_meeting('m1', notes='art', held=HELD, version=4, created='c-time')]
    cand, = _run(None)
    assert cand['ref'] == {'kind': 'meeting', 'id': 'm1', 'version': 4}
    assert cand['level'] == 'L2'
    assert cand['store'] == 'state'
    assert cand['type'] == 'MEETING'
    assert cand['source_kind'] == 'meeting'
    assert cand['source_ref'] == 'm1'
    assert cand['observed_at'] == HELD
    assert cand['text'] == 'Kickoff\nagenda'
    assert cand['authority'] == 'explicit'


def test_observed_at_falls_back_to_created_at(meetings):
    meetings.rows = [_meeting('m1', created='c-time')]
    assert _run(None)[0]['observed_at'] == 'c-time'


def test_empty_meeting_table_adds_nothing(meetings):
    assert _run(None) == []


def test_candidates_keep_row_order(meetings):
    meetings.rows = [_meeting('m2'), _meeting('m1')]
    assert [c['ref']['id'] for c in _run(None)] == ['m2', 'm1']


@pytest.fixture
def gather_calls(monkeypatch):
    calls = {'meetings': []}
    monkeypatch.setattr(assemble, 'snapshot', lambda conn: (1, None))
    monkeypatch.setattr(assemble, '_project', lambda *a, **k: None)
    monkeypatch.setattr(assemble, '_history', lambda *a, **k: None)
    monkeypatch.setattr(assemble, '_message', lambda *a, **k: None)
    monkeypatch.setattr(assemble, '_knowledge', lambda *a, **k: None)
    monkeypatch.setattr(assemble, '_meetings',
                        lambda conn, ws, pid, out: calls['meetings'].append((ws, pid)))

    def get(conn, cls, row_id):
        if cls is entities.Project:
            return SimpleNamespace(entity=SimpleNamespace(id=row_id, workspace_id='ws'))
        return SimpleNamespace(entity=SimpleNamespace(text='hello'))

    monkeypatch.setattr(assemble.rows, 'get', get)
    return calls


def test_project_gather_passes_its_project_to_meetings(gather_calls):
    assemble.gather(None, 'project', 'p1')
    assert gather_calls['meetings'] == [('ws', 'p1')]


def test_message_gather_passes_no_project_to_meetings(gather_calls):
    assemble.gather(None, 'message', 'm1')
    assert gather_calls['meetings'] == [(ids.GLOBAL_WORKSPACE, None)]
