"""Qwen T-2214 findings F3 and F5: a meeting whose notes blob cannot be read.

F3 (owner Q128): `Passes.decisions` holds its event (consumers.Hold) on an unreadable notes
blob, so the event is delivered again and the model is never run on a name alone.

F5 (owner Q129): `_meetings` (context/assemble.py) reads an unreadable blob as name-only,
so a corrupt blob does not walk out of `gather()`.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands
from archeus.core.context import assemble, notes
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.knowledge import passes
from archeus.infra.artifacts import store
from archeus.infra.db import Database
from archeus.infra.eventlog import consumers

WS = ids.GLOBAL_WORKSPACE


class _Reached(Exception):
    """The pass got past its notes read and into the model call."""


class _Calls:
    def run(self, **kw):
        raise _Reached


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actor(db):
    return Ref('system', db.writer.execute(commands.register_principal, {
        'kind': 'system', 'scopes': ['system']})['id'])


def _meeting_with_notes(db, who, sha):
    mid = ids.new_id('meeting')

    def put(tx, *, actor):
        tx.insert(entities.Meeting(id=mid, workspace_id=WS, name='Sync', held_at='2026-09-20',
                                   project_id=None, notes_artifact_id=sha), actor=actor)
        tx.append(new_event('meeting.imported', Ref('meeting', mid), actor))
    db.writer.execute(put, {'actor': who})
    return mid


def test_f3_a_missing_notes_blob_holds_the_decisions_event(db, actor, monkeypatch, tmp_path):
    # the store reads under tmp_path, so the blob is genuinely absent (owner Q128: Hold)
    monkeypatch.setattr(notes, 'artifacts', type('A', (), {
        'get': staticmethod(lambda sha: store.get(sha, home=str(tmp_path)))}))
    mid = _meeting_with_notes(db, actor, 'b' * 64)          # well-formed, never stored
    p = passes.Passes(db, actor=actor, calls=_Calls())
    with pytest.raises(consumers.Hold):
        p.decisions(mid)


def test_f5_a_corrupt_notes_blob_still_gathers_the_meeting_name(tmp_path, monkeypatch):
    sha = store.put(b'Decide the fix', home=str(tmp_path))
    with open(store.path_for(sha, home=str(tmp_path)), 'wb') as f:   # corrupt on disk
        f.write(b'tampered')
    monkeypatch.setattr(notes, 'artifacts', type('A', (), {
        'get': staticmethod(lambda s: store.get(s, home=str(tmp_path)))}))
    meeting = entities.Meeting(id=ids.new_id('meeting'), workspace_id=WS, name='Sync',
                               held_at='2026-09-20', project_id=None, notes_artifact_id=sha)
    monkeypatch.setattr(assemble.rows, 'where', lambda conn, cls, **kw: [
        SimpleNamespace(entity=meeting, version=1, created_at='2026-09-20')])
    out = []
    assemble._meetings(None, WS, None, out)
    assert [c['text'] for c in out] == ['Sync\n']


def test_r53_a_corrupt_notes_blob_runs_the_decisions_pass_name_only_and_logs_once(
        db, actor, monkeypatch, tmp_path, caplog):
    # owner answer 399: a permanently corrupt blob is name-only, one log line, cursor moves on
    sha = store.put(b'Decide the fix', home=str(tmp_path))
    with open(store.path_for(sha, home=str(tmp_path)), 'wb') as f:
        f.write(b'tampered')
    monkeypatch.setattr(notes, 'artifacts', type('A', (), {
        'get': staticmethod(lambda s: store.get(s, home=str(tmp_path)))}))
    mid = _meeting_with_notes(db, actor, sha)
    p = passes.Passes(db, actor=actor, calls=_Calls())
    with caplog.at_level('WARNING', logger='archeus.core'), pytest.raises(_Reached):
        p.decisions(mid)
    assert len([r for r in caplog.records if mid in r.getMessage()]) == 1
