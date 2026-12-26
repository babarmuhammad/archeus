"""fyq677: T-2488 findings #2 (a candidate replaced before confirmation read as expired),
#3 (an unparseable valid_until crashed context assembly) and #4 (a missing snapshot
clock let an expired window through)."""

from types import SimpleNamespace

from archeus.core.context import assemble as A


def _item(**kw):
    base = dict(id='k1', project_id='p', workspace_id='w', type='DECISION', state='CONFIRMED',
                valid_until=None, superseded_by_id=None, supersedes_id=None, source_kind='chat',
                origin='explicit', source_ref=None, title='t', text='x', constraint=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _gather(monkeypatch, item, as_of_at):
    row = SimpleNamespace(entity=item, version=1, created_at='2026-01-01T00:00:00Z')
    monkeypatch.setattr(A.rows, 'where', lambda conn, kind: [row])
    out, excluded = [], []
    A._knowledge(None, 'w', 'p', out, excluded, as_of_at=as_of_at)
    return out, excluded


def test_a_candidate_replaced_before_confirmation_keeps_its_retracted_reason(monkeypatch):
    item = _item(state='RETRACTED', valid_until='2026-01-01T00:00:00Z')
    _, excluded = _gather(monkeypatch, item, '2026-02-01T00:00:00Z')
    assert excluded[0]['reason'] == 'retracted'


def test_an_unparseable_validity_end_fails_closed_instead_of_crashing(monkeypatch):
    assert A._elapsed('not a date', '2026-02-01T00:00:00Z') is True


def test_a_missing_snapshot_clock_does_not_let_a_closed_window_through():
    assert A._elapsed('2026-01-01T00:00:00Z', None) is True


def test_an_open_window_and_no_end_still_do_not_elapse():
    assert A._elapsed(None, '2026-02-01T00:00:00Z') is False
    assert A._elapsed('2027-01-01T00:00:00Z', '2026-02-01T00:00:00Z') is False
