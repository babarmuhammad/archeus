import os

import pytest

if os.name != 'nt':    # n3_check loads ctypes.WinDLL at import
    pytest.skip('the native isolation check is Windows-only', allow_module_level=True)

from tools.pv20_mxc.native import n3_check as n3  # noqa: E402


class _Rec:
    def __init__(self):
        self.calls = []

    def record(self, case, status, detail=''):
        self.calls.append((case, status))


@pytest.mark.xfail(strict=True, reason='OWNER: n3 check() lets a journal OSError escape before '
                   'rec.record, so the case is never recorded; test_fyq714 pins the escape. '
                   'Recommendation: record the case, then surface the OSError as a setup error.')
def test_a_journal_oserror_still_records_the_case(tmp_path, monkeypatch):
    obj = object.__new__(n3.N3Check)
    obj.rec = _Rec()
    obj.journal = []
    obj.used = set()
    obj.RJ = str(tmp_path / 'n3_results.json')

    def dying(self):
        raise OSError('disk full')

    monkeypatch.setattr(n3.N3Check, '_write_journal', dying)
    case = sorted(n3.N3_CASES)[0]
    try:
        obj.check(case, 'PASS')
    except OSError:
        pass
    assert obj.rec.calls == [(case, 'PASS')]
