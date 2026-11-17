"""Qwen T-2214 findings F3 and F5: a meeting whose notes blob cannot be read.

F3: `Passes.decisions` (knowledge/passes.py) reads the notes artifact with no guard, so a
missing blob raises before the model call. The raise is recorded as the event's effect
by `_handle`, so the meeting never yields decisions.

F5: `_meetings` (context/assemble.py) catches OSError only, but `store.get` raises
ValueError for a blob that no longer hashes to its address, so the corrupt case walks
out of `gather()`.

Both probes are strict xfail: they assert the sibling behaviour (an unreadable notes blob
is a soft gap, as `_meetings` already treats a missing one). Whether corruption should
be a soft gap or a failure is an owner question, see the report.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.knowledge import passes
from archeus.infra.artifacts import store
from archeus.infra.db import Database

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


@pytest.mark.xfail(strict=True, reason='F3: passes.py:272 reads the notes blob unguarded, '
                   'so a missing blob raises before the model call')
def test_f3_a_missing_notes_blob_does_not_raise_out_of_decisions(db, actor, monkeypatch,
                                                                 tmp_path):
    # the store reads under tmp_path, so the blob is genuinely absent
    monkeypatch.setattr(passes, 'artifacts', type('A', (), {
        'get': staticmethod(lambda sha: store.get(sha, home=str(tmp_path)))}))
    mid = _meeting_with_notes(db, actor, 'b' * 64)          # well-formed, never stored
    p = passes.Passes(db, actor=actor, calls=_Calls())
    try:
        p.decisions(mid)
    except _Reached:
        return                                              # notes read; model reached
    except OSError as e:
        pytest.fail('decisions raised %s on a missing notes blob' % type(e).__name__)
    pytest.fail('decisions returned without reaching the model')


@pytest.mark.xfail(strict=True, reason='F5: assemble.py:142-145 catches OSError only, but '
                   'store.get raises ValueError for a corrupt blob, which walks out of gather')
def test_f5_a_corrupt_notes_blob_still_gathers_the_meeting_name(tmp_path, monkeypatch):
    sha = store.put(b'Decide the fix', home=str(tmp_path))
    with open(store.path_for(sha, home=str(tmp_path)), 'wb') as f:   # corrupt on disk
        f.write(b'tampered')
    monkeypatch.setattr(assemble, 'artifacts', type('A', (), {
        'get': staticmethod(lambda s: store.get(s, home=str(tmp_path)))}))
    meeting = entities.Meeting(id=ids.new_id('meeting'), workspace_id=WS, name='Sync',
                               held_at='2026-09-20', project_id=None, notes_artifact_id=sha)
    monkeypatch.setattr(assemble.rows, 'where', lambda conn, cls, **kw: [
        SimpleNamespace(entity=meeting, version=1, created_at='2026-09-20')])
    out = []
    assemble._meetings(None, WS, None, out)
    assert [c['text'] for c in out] == ['Sync\n']
