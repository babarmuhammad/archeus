"""P24 path-resolution pins (fyq1121): a drive root is never a project, sibling
folders that encode alike are ambiguous, and the trailing separator question is
parked as an owner pin.

Real temp folders only; the walk starts from the drive, so the
Windows-only tests build the encoded name from a real temp tree and raise
max_depth to cover it.
"""

import json
import os
import shutil
import tempfile

import pytest

from claude_sessions import paths


def _transcript(folder, cwds):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'session1.jsonl').write_text(
        ''.join(json.dumps({'cwd': c}) + '\n' for c in cwds), encoding='utf-8')


@pytest.mark.skipif(os.name != 'nt', reason='drive-letter walk is Windows-only')
def test_a_drive_encoded_folder_resolves_to_no_project(tmp_path):
    """'D--' decodes to the drive root D:\\ - a filesystem root is never a project."""
    folder = tmp_path / 'projects' / 'D--'
    _transcript(folder, ['D:\\'])
    assert paths.path_from_transcripts(str(folder)) is None
    assert paths.find_actual_path('D--', folder=str(folder)) is None
    assert paths._walk_for('D--') is None


@pytest.mark.skipif(os.name != 'nt', reason='drive-letter walk is Windows-only')
def test_sibling_folders_that_encode_alike_are_ambiguous():
    """'my app' and 'my-app' both encode to my-app: no answer beats the first sibling.

    Built under %LOCALAPPDATA%\\Temp because the walk must be able to list every
    level on the way down; on this machine C:\\Windows\\Temp itself is not listable.
    """
    root = tempfile.mkdtemp(prefix='fyq1121-', dir=os.path.join(os.environ['LOCALAPPDATA'], 'Temp'))
    try:
        parent = os.path.join(root, 'parent')
        os.makedirs(os.path.join(parent, 'my app'))
        os.makedirs(os.path.join(parent, 'my-app'))
        enc = paths.encode_component(os.path.join(parent, 'my-app'))
        assert paths._walk_for(enc, max_depth=12) is None

        # control: with only one of the two present the walk still answers
        os.rmdir(os.path.join(parent, 'my app'))
        assert paths._walk_for(enc, max_depth=12) == os.path.join(parent, 'my-app')
    finally:
        shutil.rmtree(root, ignore_errors=True)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a trailing separator is encoded as a trailing dash by '
    'test_gaps27_cs_store_a::test_trailing_separator_keeps_a_dash_and_stays_a_project, '
    'which pins that. Recommendation: keep the pin (a trailing separator is '
    'not normalised today); callers that pass a raw path should encode '
    'os.path.abspath(path) instead.'))
def test_trailing_separator_encodes_as_the_same_project():
    assert paths.encode_component('D:\\Work\\repo\\') == paths.encode_component('D:\\Work\\repo')
