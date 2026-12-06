"""fyq700 F2 (OWNER): a message's package leaves out a meeting imported into a project.
Pinned by tests/v1/unit/test_gaps16_context_assemble_a.py (workspace scope drops a
project-linked meeting; message gather passes project None), against p7-design-gate §9
and §9 D17 (notes imported and then asked about are known when the question is read)."""

from types import SimpleNamespace

import pytest

from archeus.core.context import assemble, notes
from archeus.core.domain import entities


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="OWNER fyq700 F2: "
                   "_meetings(project None) drops project-linked meetings; pinned by "
                   "test_gaps16 and contradicts p7-design-gate §9 D17")
def test_a_meeting_imported_into_a_project_is_a_message_candidate(monkeypatch):
    meeting = SimpleNamespace(
        entity=SimpleNamespace(id='m1', name='Kickoff', project_id='p1', workspace_id='ws',
                               notes_artifact_id=None, held_at='2026-10-30T09:00:00.000Z'),
        version=1, created_at='2026-01-01T00:00:00.000Z')
    monkeypatch.setattr(assemble.rows, 'where', lambda conn, cls, **kw: [meeting])
    monkeypatch.setattr(notes, 'artifacts', SimpleNamespace(get=lambda _id: ''))
    out = []
    assemble._meetings(None, 'ws', None, out)
    assert [c['ref']['id'] for c in out] == ['m1']
