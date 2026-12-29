"""fyq812 (Qwen T-2523 F2, F8; T-2524 F7): the containment denial row proves a denial,
the mutation run rebuilds even when restoring fails, and a non-string fixture_parent
is refused rather than raised."""
import importlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))

from tools.pv20_mxc.native import n1_check  # noqa: E402
from tools.pv20_mxc.controller import verify_manifest  # noqa: E402
from tools.pv20_mxc.fixtures import Refused  # noqa: E402


class _Rec:
    def __init__(self):
        self.rows = []

    def record(self, case, status, detail):
        self.rows.append((case, status, detail))


def _listing(monkeypatch, denied_rc, denied_out):
    def fake_run(name, argv, work, extra=None, timeout=90):
        if name.startswith('pos-'):
            return 0, 'known.txt'
        return denied_rc, denied_out

    monkeypatch.setattr(n1_check, '_run_container', fake_run)


def test_a_denied_listing_whose_folder_is_missing_is_a_fail(monkeypatch):
    _listing(monkeypatch, 1, 'File Not Found')
    rec = _Rec()
    ok = n1_check._list_pair(rec, 'case', 'outside-list', 'work', 'granted', 'known.txt',
                             'missing', 'secret.txt')
    assert ok is False
    assert rec.rows[-1][1] == 'FAIL'


def test_a_denied_listing_that_names_the_denial_passes(monkeypatch):
    _listing(monkeypatch, 1, 'Access is denied.')
    rec = _Rec()
    ok = n1_check._list_pair(rec, 'case', 'outside-list', 'work', 'granted', 'known.txt',
                             'denied', 'secret.txt')
    assert ok is True
    assert rec.rows[-1][1] == 'PASS'


def test_settle_rebuilds_even_when_the_restore_refuses(monkeypatch):
    p18 = importlib.import_module('mutate_p18')
    built = []

    def refuse(files):
        raise SystemExit('NOT RESTORED')

    monkeypatch.setattr(p18, '_restore', refuse)
    monkeypatch.setattr(p18, '_build', lambda: built.append(True))
    with pytest.raises(SystemExit, match='NOT RESTORED'):
        p18._settle({}, True)
    assert built == [True]


def _manifest(parent):
    return {'fixture_parent': parent, 'candidate_sha': 'a' * 40, 'protocol_hash': 'b' * 64,
            'batch_id': 'fake-batch', 'os_build': 'fake-build', 'architecture': 'x64',
            'command_ids': ['c1'], 'runtime_hashes': {'probe.exe': 'h' * 64},
            'approved_capability_inventory': ['cap'], 'fixture_inventory': ['inv'],
            'executed_file_hashes': {'probe.exe': 'h' * 64}}


@pytest.mark.parametrize('parent', [123, ['x'], {'a': 1}])
def test_a_non_string_fixture_parent_is_refused(parent):
    with pytest.raises(Refused):
        verify_manifest(_manifest(parent))
