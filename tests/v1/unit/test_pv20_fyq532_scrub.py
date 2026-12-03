"""T-2395 (Qwen review r60-b): a Windows profile path in a stored route-decision reason must
not reach a reader, with or without a home registry; a None reason ends a call instead of
raising; the POSIX and drive shapes come from one component list. Synthetic names only."""

from types import SimpleNamespace

from archeus.core.application import calls
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes, scrub_posix_shape, scrub_shape
from archeus.core.redact import redact
from archeus.core.world import status

WIN = r'C:\Users\riley\proj'


def _stored(text):
    # what end_call writes: the POSIX shape only, then the secret redaction
    return redact(scrub_posix_shape(text))


def test_status_reason_hides_profile_name_without_registry():
    stored = _stored('stderr ' + WIN + r'\file')
    assert 'riley' not in status._scrubbed(stored, Homes())


def test_status_reason_hides_profile_name_with_homes_none():
    stored = _stored('stderr ' + WIN + r'\file')
    assert 'riley' not in status._scrubbed(stored, None)


def test_keyed_secret_name_before_drive_path_keeps_profile_hidden():
    assert 'riley' not in scrub_shape(_stored('Pwd=' + WIN))
    assert 'riley' not in scrub_shape(_stored('password=' + WIN))
    assert 'riley' not in scrub_shape(_stored('--password ' + WIN))


def test_end_call_accepts_reason_none(monkeypatch):
    class _Tx:
        def __init__(self):
            self.row = SimpleNamespace(entity=SimpleNamespace(
                outcome=None, subject=SimpleNamespace(kind='other'),
                account_id=None, account_ref=None, purpose='x', workspace_id=None,
                project_id=None))
            self.written = None

        def get(self, cls, entity_id):
            return self.row

        def update(self, cls, entity_id, fields, actor):
            self.written = fields

        def append(self, event):
            pass

    monkeypatch.setattr(calls, 'new_event', lambda *a, **k: None)
    tx = _Tx()
    out = calls.end_call(tx, actor=Ref('brain', 'b1'), route_decision_id=ids.new_id('route_decision'),
                         outcome={'state': 'failed', 'reason': None}, spawned=False)
    assert out['state'] == 'failed'
    assert tx.written['outcome']['reason'] is None


def test_posix_and_drive_shapes_share_one_tail():
    posix = '/home/riley/x'
    assert scrub_posix_shape(posix) == scrub_shape(posix) == 'its home/x'
    assert scrub_posix_shape(WIN) == WIN
