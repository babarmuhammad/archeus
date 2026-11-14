"""Round-23 gaps: win32_mxc.environment_block keeps '=' and empty values, and the
Win32Api platform refusal never reaches the DLL loader. The duplicate, order,
empty-mapping and bad-entry cases are already pinned in test_mxc_native_gaps.py."""

import ctypes as c

import pytest

from archeus.node import win32_mxc as w


def test_environment_block_keeps_equals_and_empty_in_values():
    assert w.environment_block({'A': 'x=y=z'})[:9] == 'A=x=y=z\0\0'
    assert w.environment_block({'A': ''})[:4] == 'A=\0\0'


def test_non_windows_refusal_never_loads_kernel32(monkeypatch, tmp_path):
    loads = []
    monkeypatch.setattr(w.sys, 'platform', 'linux')
    monkeypatch.setattr(c, 'WinDLL', lambda *a, **k: loads.append(a), raising=False)
    with pytest.raises(RuntimeError, match='Win32Api requires Windows'):
        w.Win32Api(tmp_path)
    assert loads == []
