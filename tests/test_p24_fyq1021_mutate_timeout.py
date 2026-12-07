"""fyq1021 (T-2538 F12b): MUTATE_TIMEOUT_S must reject non-ASCII digits with the SystemExit guard.

'²'.isdigit() is True and int('²') raises ValueError, so the guard must test isascii() too.
(Arabic-Indic '٣' is a decimal digit: int() accepts it, so it is not part of the defect.)
"""

import importlib.util
import os

import pytest


@pytest.mark.parametrize('raw', ['²', '①'])
def test_mutate_timeout_rejects_unicode_digits(monkeypatch, raw):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    monkeypatch.setenv('MUTATE_TIMEOUT_S', raw)
    spec = importlib.util.spec_from_file_location('mutate_p11_fyq1021', os.path.join(root, 'tools', 'mutate_p11.py'))
    mp = importlib.util.module_from_spec(spec)
    with pytest.raises(SystemExit, match='MUTATE_TIMEOUT_S'):
        spec.loader.exec_module(mp)
