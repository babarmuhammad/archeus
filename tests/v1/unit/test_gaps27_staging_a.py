"""The gaps in archeus/node/staging.py not pinned by name elsewhere in tests/v1:

- _entry (staging.py:41-49): a missing entry is unreadable; a directory where a file is
  expected is refused.
- _plan (staging.py:120-128): a runtime without python.exe, without its versioned DLL or
  without Lib is refused; a runtime file that is a symlink is refused as an alias.
- _dest (staging.py:158-160): a file standing where a parent folder should be is refused
  and nothing is created.
- _ancestors (staging.py:266-271): a file standing in the path of a grant is refused.
- verify_mxc via stage_mxc (staging.py:396-397, 409-412): a pin that escapes the
  destination is refused and nothing is written outside it.
- stage_agent (staging.py:394): a destination that is an existing file is refused and
  left as it was.

Every path is under tmp_path; archeus_home and runtime_dir are monkeypatched to it where a
probe reaches them. No real home, no subprocess, no network. A symlink is made where the
platform allows it and the probe skips where it does not.
"""

import hashlib
import os

import pytest

from archeus.node import staging as st


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / 'home'
    h.mkdir()
    (h / 'runtime').mkdir()
    monkeypatch.setattr(st.paths, 'archeus_home', lambda: str(h))
    monkeypatch.setattr(st.paths, 'runtime_dir', lambda: str(h / 'runtime'))
    return h


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _runtime(root, names):
    root.mkdir()
    for name in names:
        if name == 'Lib':
            (root / 'Lib').mkdir()
            (root / 'Lib' / 'os.py').write_bytes(b'os')
        else:
            (root / name).write_bytes(name.encode())
    return root


def _hook(tmp_path):
    hook = tmp_path / 'hook.py'
    hook.write_bytes(b'print(1)')
    return str(hook)


def test_entry_refuses_a_missing_entry_as_unreadable(tmp_path):
    with pytest.raises(st.StageError, match='unreadable entry'):
        st._entry(str(tmp_path / 'absent'))


def test_entry_refuses_a_directory_where_a_file_is_expected(tmp_path):
    with pytest.raises(st.StageError, match='not the plain entry expected'):
        st._entry(str(tmp_path), False)


@pytest.mark.parametrize('missing', ['python.exe', 'python312.dll', 'Lib'])
def test_plan_refuses_a_runtime_missing_a_required_member(tmp_path, missing):
    names = [n for n in ('python.exe', 'python312.dll', 'Lib') if n != missing]
    root = _runtime(tmp_path / 'runtime', names)
    with pytest.raises(st.StageError, match='the runtime has no %s' % missing):
        st._plan(str(root), _hook(tmp_path), (3, 12))


def test_plan_refuses_a_runtime_file_that_is_a_symlink(tmp_path):
    root = _runtime(tmp_path / 'runtime', ('python.exe', 'python312.dll', 'Lib'))
    real = tmp_path / 'elsewhere.exe'
    real.write_bytes(b'python')
    (root / 'python.exe').unlink()
    try:
        os.symlink(str(real), str(root / 'python.exe'))
    except OSError:
        pytest.skip('symlinks are not available here')
    with pytest.raises(st.StageError, match='an alias, never followed'):
        st._plan(str(root), _hook(tmp_path), (3, 12))


def test_dest_refuses_a_file_standing_where_a_folder_should_be(home, tmp_path):
    top = tmp_path / 'stage'
    top.mkdir()
    (top / 'Lib').write_bytes(b'not a folder')
    with pytest.raises(st.StageError, match='not the plain entry expected'):
        st._dest(str(top), 'Lib/os.py')
    assert (top / 'Lib').read_bytes() == b'not a folder'
    assert sorted(p.name for p in top.iterdir()) == ['Lib']


def test_ancestors_refuses_a_file_in_the_path_of_a_grant(tmp_path):
    blocker = tmp_path / 'blocker.txt'
    blocker.write_bytes(b'file')
    with pytest.raises(st.StageError):
        st._ancestors(str(blocker / 'grant'))


def test_stage_mxc_refuses_a_pin_that_escapes_the_destination(tmp_path):
    source = tmp_path / 'sdk'
    (source / 'bin' / 'x64').mkdir(parents=True)
    package = b'{"name": "@microsoft/mxc-sdk", "version": "1.0.1"}'
    exe = b'wxc'
    (source / 'package.json').write_bytes(package)
    (source / 'bin' / 'x64' / 'wxc-exec.exe').write_bytes(exe)
    pins = {
        'package.json': _sha(package),
        'bin/x64/wxc-exec.exe': _sha(exe),
        '../escape.txt': _sha(b'escape'),
    }
    destination = tmp_path / 'dest'
    with pytest.raises(st.StageError):
        st.stage_mxc(str(source), str(destination), pins=pins)
    assert not (tmp_path / 'escape.txt').exists()
    assert not destination.exists()


def test_stage_agent_refuses_a_destination_that_is_a_file_and_leaves_it(tmp_path):
    source = tmp_path / 'agent'
    source.mkdir()
    exe = b'claude'
    (source / 'claude.exe').write_bytes(exe)
    destination = tmp_path / 'taken'
    destination.write_bytes(b'keep')
    with pytest.raises(st.StageError, match='destination exists'):
        st.stage_agent(str(source), str(destination), pins={'claude.exe': _sha(exe)})
    assert destination.read_bytes() == b'keep'
