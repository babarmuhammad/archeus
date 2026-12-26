"""T-1485: gap probes for the verifier environment in archeus/harnesses/base.py (474-531):
_profile, _inside, _absolute, _windows_rows and _verifier_env.

Ranked, fail-closed first: the toolchain and scratch refusals, the Windows root refusals,
then the exact values the environment is built from. Synthetic directories and values only:
no process, no real environment read back, no real profile. `_WINDOWS`, `SystemRoot`,
USERPROFILE/HOME and TEMP are faked; `archeus_home()` is pointed at tmp_path.

Dropped: `_inside` (base.py:480-486), already pinned by test_BA19 and test_BA20 in
test_gaps_harnesses_base.py. The ancestor probe (base.py:519-521) records current behaviour
without an xfail: a toolchain that is an ancestor of scratch is accepted; its caller
(local.py:1459 via worker.py:250 toolchain()) was not traced.
"""

import os

import pytest

from archeus.harnesses import base


@pytest.fixture
def world(tmp_path, monkeypatch):
    d = {k: tmp_path / k for k in ('Windows', 'profile', 'core-temp', 'stage-py', 'scratch')}
    for p in d.values():
        p.mkdir()
    (d['Windows'] / 'System32').mkdir()
    (d['Windows'] / 'System32' / 'cmd.exe').write_text('')
    monkeypatch.setattr(base, '_WINDOWS', True)
    monkeypatch.setattr(base, 'archeus_home', lambda: str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('SystemRoot', str(d['Windows']))
    for k in ('USERPROFILE', 'HOME'):
        monkeypatch.setenv(k, str(d['profile']))
    for k in ('TEMP', 'TMP'):
        monkeypatch.setenv(k, str(d['core-temp']))
    return {k: str(v) for k, v in d.items()}


def test_a_toolchain_equal_to_scratch_refuses_and_a_sibling_is_accepted(world):
    with pytest.raises(ValueError, match='toolchain'):
        base._verifier_env([world['scratch']], world['scratch'])
    env = base._verifier_env([world['stage-py']], world['scratch'])
    assert env['PATH'] == world['stage-py']


def test_a_scratch_or_toolchain_that_is_a_file_refuses(world, tmp_path):
    f = tmp_path / 'a-file'
    f.write_text('')
    with pytest.raises(ValueError):
        base._verifier_env([world['stage-py']], str(f))
    with pytest.raises(ValueError):
        base._verifier_env([str(f)], world['scratch'])


@pytest.mark.skipif(os.name != 'nt', reason='drive-relative and rooted paths are Windows forms')
def test_a_drive_relative_or_rooted_without_drive_toolchain_refuses_on_windows(world):
    drive = os.path.splitdrive(world['stage-py'])[0]
    for bad in (drive + 'bin', '\\bin'):
        with pytest.raises(ValueError):
            base._verifier_env([bad], world['scratch'])


def test_profile_is_the_three_directories_under_home_and_never_the_account_profile(tmp_path):
    home = str(tmp_path / 'h')
    assert base._profile(home) == (
        home, os.path.join(home, 'AppData', 'Roaming'), os.path.join(home, 'AppData', 'Local'))


def test_every_profile_and_temp_name_is_exactly_its_scratch_path(world):
    env = base._verifier_env([world['stage-py']], world['scratch'])
    s = world['scratch']
    assert env['TEMP'] == env['TMP'] == os.path.join(s, 'tmp')
    assert env['USERPROFILE'] == env['HOME'] == s
    assert env['APPDATA'] == os.path.join(s, 'AppData', 'Roaming')
    assert env['LOCALAPPDATA'] == os.path.join(s, 'AppData', 'Local')
    assert env['HOMEDRIVE'] == os.path.splitdrive(s)[0]
    assert env['HOMEPATH'] == os.path.splitdrive(s)[1]


@pytest.mark.parametrize('banned', ['home', 'archeus_home', 'TEMP'])
def test_a_system_root_inside_the_account_home_archeus_home_or_temp_refuses(world, tmp_path,
                                                                            monkeypatch, banned):
    where = {'home': world['profile'], 'archeus_home': str(tmp_path / 'archeus-home'),
             'TEMP': world['core-temp']}[banned]
    fake = os.path.join(where, 'Windows')
    os.makedirs(os.path.join(fake, 'System32'))
    open(os.path.join(fake, 'System32', 'cmd.exe'), 'w').close()
    monkeypatch.setenv('SystemRoot', fake)
    with pytest.raises(ValueError, match='SystemRoot is not a usable'):
        base._verifier_env([world['stage-py']], world['scratch'])


def test_a_system_root_without_system32_cmd_exe_refuses_naming_comspec(world):
    os.remove(os.path.join(world['Windows'], 'System32', 'cmd.exe'))
    with pytest.raises(ValueError, match='ComSpec'):
        base._windows_rows([])


def test_a_relative_system_root_refuses_on_windows(world, monkeypatch):
    monkeypatch.setenv('SystemRoot', os.path.join('relative', 'Windows'))
    with pytest.raises(ValueError, match='SystemRoot is not a usable'):
        base._windows_rows([])


def test_probe_an_ancestor_of_scratch_is_accepted_as_toolchain_current_behaviour(world, tmp_path):
    env = base._verifier_env([str(tmp_path)], world['scratch'])
    assert env['PATH'] == str(tmp_path)
