"""fyq698 triage: an access-denial listing whose launcher never ran is a FAIL,
not a PASS (review T-9338 #1)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.pv20_mxc.native import n1_check


class _Rec:
    def __init__(self):
        self.rows = []

    def record(self, case, status, detail):
        self.rows.append((case, status, detail))


def test_listing_denial_whose_launcher_never_ran_is_a_fail(monkeypatch):
    def fake_run(name, argv, work, extra=None, timeout=90):
        if name.startswith('pos-'):
            return 0, 'known.txt'
        return None, 'launcher timeout'

    monkeypatch.setattr(n1_check, '_run_container', fake_run)
    rec = _Rec()
    ok = n1_check._list_pair(rec, 'case', 'outside-list', 'work', 'granted', 'known.txt',
                             'denied', 'secret.txt')
    assert ok is False
    assert rec.rows and rec.rows[-1][1] == 'FAIL'
    assert 'did not complete' in rec.rows[-1][2]
