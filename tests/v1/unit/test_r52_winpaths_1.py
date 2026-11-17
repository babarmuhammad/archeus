"""R52 Windows path-trick probes for archeus: core/policy/rules.inside (containment
of a request path in a base glob) and core/homes canonical spelling. Pure string
inputs; nothing touches the disk or a real device.

Strict xfail names the source line. On Windows a path segment whose stem is a
device name (CON, NUL, COM1, ...) is the device, whatever the extension, so it is
never a plain file inside a base.
"""

import pytest

from archeus.core import homes
from archeus.core.policy import rules as R

_DEVICES = ['base/CON', 'base/con.txt', 'base/NUL.log', 'base/AUX ', 'base/COM1',
            'base/lpt9.dat', 'base/PRN.', 'base/sub/NUL']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='archeus/core/policy/rules.py:172 inside() treats a device name '
                          '(CON, NUL, COM1, ...) inside base/** as an ordinary file; _clean (:121) '
                          'drops the trailing dot but keeps the device stem')
@pytest.mark.parametrize('path', _DEVICES)
def test_a_device_name_is_not_a_plain_file_inside_a_base(path):
    assert R.inside(path, 'base/**') is False


@pytest.mark.parametrize('path', [
    'base/../x', 'base/.. /x', 'base/a\\..\\..\\x', 'base/.. .', '../base/x',
    'C:foo', 'C:/base/x', '//server/share/x', '/base/x', 'base/x\x00y',
])
def test_a_traversal_drive_unc_or_nul_is_never_inside_a_base(path):
    assert R.inside(path, 'base/**') is False


def test_a_plain_name_under_the_base_is_inside():
    assert R.inside('base/src/x.py', 'base/**') is True


@pytest.mark.parametrize('raw, want', [
    ('C:\\Users', 'C:/Users'),
    ('\\\\?\\C:\\Users', 'C:/Users'),
])
def test_a_windows_absolute_path_canonicalises_to_one_spelling(raw, want):
    got = homes.norm_path(raw, platform='win32')
    assert got is not None and got.lower() == want.lower()


@pytest.mark.parametrize('raw', ['C:foo', 'C:', 'relative\\dir', '', None])
def test_a_drive_relative_or_empty_path_is_not_a_canonical_absolute_path(raw):
    assert homes.norm_path(raw, platform='win32') is None
