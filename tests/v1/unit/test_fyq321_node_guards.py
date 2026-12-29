"""fyq321 (triage r53 T-9012.3, T-9012.4): node and path guards.

T-9012.3: the linkscan walk has an entry cap like the confined walk's; a tree past the
cap is refused rather than walked to the end.
T-9012.4: CLOCK$ is a Windows device name and is refused by device_name, as CON and NUL
are.
"""


import pytest

from archeus.infra import paths
from archeus.node import linkscan


def test_linkscan_refuses_a_tree_past_its_entry_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(linkscan, 'MAX_ENTRIES', 5)
    for i in range(6):
        (tmp_path / ('f%d' % i)).write_text('x', encoding='utf-8')
    with pytest.raises(OSError):
        linkscan.multi_linked_files(str(tmp_path))


def test_linkscan_walks_a_tree_within_its_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(linkscan, 'MAX_ENTRIES', 5)
    (tmp_path / 'one').write_text('x', encoding='utf-8')
    assert linkscan.multi_linked_files(str(tmp_path)) == []


def test_clock_device_name_is_refused():
    assert paths.device_name('CLOCK$') is True
    assert paths.device_name('clock$.txt') is True
    assert paths.device_name('clockwork') is False
