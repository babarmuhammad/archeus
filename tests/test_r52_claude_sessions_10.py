"""R52 Windows path-trick probes for claude_sessions: store.py (project and session
folder names from the wire) and paths.py (request directories and the encoder).

Pure string inputs and fakes only. Nothing is created on disk under a device name,
so the probes pass on Linux and macOS as well as Windows.
"""

import os

import pytest

from claude_sessions import paths
from claude_sessions import store

_DEVICE_AND_TRICK_NAMES = [
    'CON', 'con', 'NUL', 'AUX', 'PRN', 'COM1', 'lpt9',
    'CON.txt', 'NUL.log', 'CON ', 'NUL.', 'AUX..',
    'name::$DATA', 'proj:stream', 'PROGRA~1', 'C:foo', 'C:\\Users',
    '\\\\?\\C', '\\\\.\\NUL', '\\\\server\\share', 'a\\b', 'a/b', 'a\x00b',
    '..', '.', '', ' a', 'a ', 'a.',
]


@pytest.mark.parametrize('name', _DEVICE_AND_TRICK_NAMES)
def test_a_windows_trick_name_is_not_an_encoded_project_or_session_name(name):
    assert store.is_encoded(name) is False


@pytest.mark.parametrize('name', _DEVICE_AND_TRICK_NAMES)
def test_a_windows_trick_name_cannot_name_a_project_folder_or_a_session_file(name, tmp_path):
    with pytest.raises(ValueError):
        store.project_folder(str(tmp_path), name)
    with pytest.raises(ValueError):
        store.session_file(str(tmp_path), 'C--Users-me', name)


def test_a_case_changed_drive_and_a_mixed_separator_encode_to_dashes_only():
    assert paths.encode_component('c:\\users/me app') == 'c--users-me-app'
    assert paths.encode_component('C:\\Users') == 'C--Users'


def test_a_unc_and_a_device_prefix_encode_without_a_separator_left():
    for raw in ('\\\\server\\share\\proj', '\\\\?\\C:\\proj', '\\\\.\\C:\\proj'):
        enc = paths.encode_component(raw)
        assert enc and all(c.isalnum() or c == '-' for c in enc), raw
        assert store.is_encoded(enc), raw


def test_a_directory_request_with_a_nul_byte_is_refused_not_raised(tmp_path):
    assert paths.resolve_dir(str(tmp_path) + '\x00x') == ''
    assert paths.resolve_dir('C:foo') in ('', os.path.abspath('C:foo'))


def test_a_directory_request_with_a_trailing_separator_is_the_plain_directory(tmp_path):
    d = tmp_path / 'proj'
    d.mkdir()
    assert paths.resolve_dir(str(d) + os.sep) == os.path.abspath(str(d))
