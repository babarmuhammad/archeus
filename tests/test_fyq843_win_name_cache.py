"""fyq843 (T-2389 review F3): the Windows short and long name cache holds a bounded number
of entries, so a long-lived Core fed many distinct ~-shaped paths does not grow forever."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core import homes as H


def test_the_name_cache_stays_bounded_under_many_distinct_paths(monkeypatch):
    def fake_api(api):
        def f(path, buf, size):
            buf.value = path.upper()
            return len(path)
        return f

    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setattr(H, '_win_api', fake_api)
    H._win_names.clear()
    try:
        for i in range(H.WIN_NAMES_MAX + 500):
            assert H._win_name('C:\\Users\\x\\%d' % i, 'GetLongPathNameW') == 'C:\\USERS\\X\\%d' % i
        assert len(H._win_names) <= H.WIN_NAMES_MAX
    finally:
        H._win_names.clear()
