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


def _bare(tmp_path):
    obj = object.__new__(n3.N3Check)
    obj.rec = _Rec()
    obj.journal = []
    obj.used = set()
    obj.RJ = str(tmp_path / 'n3_results.json')
    return obj


def test_a_journal_write_that_dies_keeps_the_previous_file(tmp_path, monkeypatch):
    obj = _bare(tmp_path)
    (tmp_path / 'n3_results.json').write_text('OLD', encoding='utf-8')

    def dying_dump(data, fh, **kwargs):
        fh.write('[{"case"')
        raise OSError('disk full')

    monkeypatch.setattr(n3.json, 'dump', dying_dump)
    with pytest.raises(OSError):
        obj.check('host-controls', 'PASS')
    assert (tmp_path / 'n3_results.json').read_text(encoding='utf-8') == 'OLD'
    assert obj.rec.calls == []
