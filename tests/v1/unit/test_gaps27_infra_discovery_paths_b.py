"""T-2187 (P20): probes of archeus/infra/discovery.py and archeus/infra/paths.py.

Confirmed defects, fixed by T-2191; each is now a plain pin.
    test_read_core_json_refuses_a_boolean_port                     discovery.py:127-128 JSON true passes isinstance(int) as port 1
    test_read_local_token_treats_a_non_utf8_file_as_absent          discovery.py:214-217 only OSError is caught; UnicodeDecodeError escapes
    test_read_local_token_strips_a_byte_order_mark                  discovery.py:215 BOM stays in the token string, so it never matches
    test_a_legacy_component_with_a_trailing_space_is_refused        paths.py:84-88 '.archeus ' passes the legacy guard (NTFS: same dir)
    test_a_relative_home_fallback_is_refused_not_bound_to_the_cwd   paths.py:63-64,79-80 relative HOME/USERPROFILE resolved against cwd

Passing pins (correct behaviour the existing suites leave open):
    test_read_core_json_accepts_the_port_boundaries                 discovery.py:127-128 ports 1 and 65535 are the range ends
    test_a_directory_at_either_discovery_file_reads_as_absent       discovery.py:122-126, 214-217 OSError branches
    test_archeus_home_drops_a_trailing_separator                    paths.py:81 abspath normalises the trailing separator
    test_archeus_home_normalises_mixed_separators                   paths.py:81 forward and back slashes mixed (Windows)
    test_archeus_home_keeps_a_unc_share                             paths.py:28-34 is_absolute, splitdrive keeps the share (Windows)
    test_archeus_home_refuses_a_drive_relative_or_rootless_value    paths.py:68-69 C:rel, C:, \\rel refused (Windows)
    test_archeus_home_strips_whitespace_around_an_explicit_value    paths.py:65-66 surrounding spaces stripped before the check

Everything lives under tmp_path or a monkeypatched ARCHEUS_HOME; no real home, no core.json.
archeus_home() is called with an explicit environ that names HOME and USERPROFILE, so no
expanduser fallback reads the real profile. The trailing-space probe is Windows-only: on
POSIX the name is a different directory, so there is no alias to refuse.
"""

import os

import pytest

from archeus.infra import discovery, paths

NT_ONLY = pytest.mark.skipif(os.name != 'nt', reason='Windows path rules')


def _outcome(fn):
    """('returned', value) or ('raised', message): lets an assert, not a raises block, fail."""
    try:
        return ('returned', fn())
    except Exception as e:  # noqa: BLE001 - the probe reports what escaped
        return ('raised', str(e))


def _env(tmp_path, **extra):
    home = str(tmp_path / 'h')
    env = {'HOME': home, 'USERPROFILE': home}
    env.update(extra)
    return env


def _write_core_json(data):
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(data)


def _write_token(data):
    discovery.ensure_run_dir()
    with open(discovery.local_token_path(), 'wb') as f:
        f.write(data)


# ── discovery: the core.json reader ──

@pytest.mark.parametrize('port', [1, 65535], ids=['lowest', 'highest'])
def test_read_core_json_accepts_the_port_boundaries(archeus_home, port):
    _write_core_json(('{"pid": 4242, "create_time": 1, "port": %d}' % port).encode())
    info = discovery.read_core_json()
    assert info is not None and info['port'] == port


def test_read_core_json_refuses_a_boolean_port(archeus_home):
    _write_core_json(b'{"pid": 4242, "create_time": 1, "port": true}')
    info = discovery.read_core_json()
    assert info is None


def test_read_core_json_refuses_a_boolean_pid(archeus_home):
    """`True` is an int: taken as a pid it names pid 1 once the reader casts it."""
    _write_core_json(b'{"pid": true, "create_time": 1, "port": 8111}')
    assert discovery.read_core_json() is None


@pytest.mark.parametrize('create_time', [True, False], ids=['true', 'false'])
def test_read_core_json_refuses_a_boolean_create_time(archeus_home, create_time):
    _write_core_json(('{"pid": 4242, "create_time": %s, "port": 8111}'
                      % ('true' if create_time else 'false')).encode())
    assert discovery.read_core_json() is None


@pytest.mark.parametrize('create_time', ['null', '1', '"Mon Jan  1 00:00:00 2026"'],
                         ids=['unreadable', 'int', 'bsd-lstart'])
def test_read_core_json_keeps_every_create_time_a_platform_reports(archeus_home, create_time):
    """None is what discover() reads as unidentifiable; an int is Windows and Linux;
    the BSD `ps lstart` value is a string. All three stay readable."""
    _write_core_json(('{"pid": 4242, "create_time": %s, "port": 8111}' % create_time).encode())
    info = discovery.read_core_json()
    assert info is not None and info['pid'] == 4242


# ── discovery: the local token reader ──

def test_read_local_token_treats_a_non_utf8_file_as_absent(archeus_home):
    _write_token(b'\xff\xfe\x00bad')
    outcome = _outcome(discovery.read_local_token)
    assert outcome == ('returned', None)


def test_read_local_token_strips_a_byte_order_mark(archeus_home):
    _write_token(b'\xef\xbb\xbftok-abc\n')
    assert discovery.read_local_token() == 'tok-abc'


def test_a_directory_at_either_discovery_file_reads_as_absent(archeus_home):
    discovery.ensure_run_dir()
    os.makedirs(discovery.core_json_path())
    os.makedirs(discovery.local_token_path())
    assert discovery.read_core_json() is None
    assert discovery.read_local_token() is None


# ── paths: ARCHEUS_HOME resolution ──

@pytest.mark.parametrize('plat', ['linux', 'win32'])
def test_archeus_home_drops_a_trailing_separator(tmp_path, plat):
    target = os.path.join(str(tmp_path), 'v1')
    got = paths.archeus_home(_env(tmp_path, ARCHEUS_HOME=target + os.sep), plat)
    assert got == os.path.abspath(target)


@NT_ONLY
def test_archeus_home_normalises_mixed_separators():
    got = paths.archeus_home({'ARCHEUS_HOME': 'C:/Users/u\\v1/x',
                              'HOME': 'C:\\Users\\u', 'USERPROFILE': 'C:\\Users\\u'}, 'win32')
    assert got == 'C:\\Users\\u\\v1\\x'


@NT_ONLY
def test_archeus_home_keeps_a_unc_share():
    got = paths.archeus_home({'ARCHEUS_HOME': '\\\\server\\share\\v1',
                              'HOME': 'C:\\Users\\u', 'USERPROFILE': 'C:\\Users\\u'}, 'win32')
    assert got == '\\\\server\\share\\v1'


@NT_ONLY
@pytest.mark.parametrize('value', ['C:rel', 'C:', '\\rel'],
                         ids=['drive-relative', 'drive-only', 'rootless'])
def test_archeus_home_refuses_a_drive_relative_or_rootless_value(tmp_path, value):
    with pytest.raises(ValueError, match='absolute'):
        paths.archeus_home(_env(tmp_path, ARCHEUS_HOME=value), 'win32')


def test_archeus_home_strips_whitespace_around_an_explicit_value(tmp_path):
    target = os.path.join(str(tmp_path), 'v1')
    got = paths.archeus_home(_env(tmp_path, ARCHEUS_HOME='  ' + target + '  '), 'linux')
    assert got == os.path.abspath(target)


@NT_ONLY
def test_a_legacy_component_with_a_trailing_space_is_refused(tmp_path):
    spelled = os.path.join(str(tmp_path), '.archeus ', 'v1')
    outcome = _outcome(lambda: paths.archeus_home(_env(tmp_path, ARCHEUS_HOME=spelled), 'win32'))
    assert outcome[0] == 'raised' and 'legacy' in outcome[1]


def test_a_trailing_space_is_no_alias_for_the_legacy_directory_on_posix(tmp_path):
    """The trailing-space rule is Windows naming. On POSIX '.archeus ' is a directory
    of its own, so a home inside it is valid, not a legacy one."""
    spelled = os.path.join(str(tmp_path), '.archeus ', 'v1')
    got = paths.archeus_home(_env(tmp_path, ARCHEUS_HOME=spelled), 'linux')
    assert got == os.path.abspath(spelled)


@pytest.mark.parametrize('plat,key', [('linux', 'HOME'), ('win32', 'USERPROFILE')],
                         ids=['linux-home', 'windows-userprofile'])
def test_a_relative_home_fallback_is_refused_not_bound_to_the_cwd(plat, key):
    env = {'HOME': 'relhome', 'USERPROFILE': 'relhome'}
    outcome = _outcome(lambda: paths.archeus_home(env, plat))
    assert outcome[0] == 'raised'
