"""T-1838 - gap probes for claude_sessions/paths.py and claude_sessions/jsonstore.py.

Existing coverage this file does not repeat: tests/test_paths.py,
tests/test_gaps3_claude_sessions_paths.py, tests/test_gaps7_claude_sessions_paths.py,
tests/test_gaps6_claude_sessions_jsonstore.py.

paths.py probes, with the source lines each one leans on:
 1. :16-17   encode_component on drive, UNC, trailing and mixed separators, '..',
             empty, accented and CJK names
 2. :16-17   a non-string argument raises TypeError (pinned current behaviour)
 3. :20-27   resolve_dir: whitespace, a NUL byte, trailing separator, '..', a
             unicode directory name, $VAR and ~ expansion against tmp_path only
 4. :23      resolve_dir on a non-string request body value crashes (defect); the
             caller gui_api.py:3210 passes body.get('path') straight in

jsonstore.py probes:
 5. :35-36, :51  expect=None with no default crashes (defect); :51 guards expect
                 against None, so None is an accepted value
 6. :35-36, :51  expect=None accepts any top-level JSON type
 7. :67-69   _copy is shallow: nested mutation of the default leaks into it (defect)
 8. :67-72   a non-container default comes back as the same object
 9. :44-46, :55  a directory at the path is an OS-level read failure: the path is
                 marked unreadable, nothing is moved; a later absent or good read
                 clears the mark
10. :47-50   a corrupt read after an OS error leaves the earlier unreadable mark in
             place (defect, the mark's comment at :24 says "most recent read")
11. :75-81   a second quarantine in the same second takes a fresh suffix and keeps
             every earlier file
12. :60-64   save writes the file and leaves no temp file behind

Atomic writer probes, source config.py:778-835 (write_atomic, reached through
jsonstore.save -> write_json_atomic):
13. :804-833  a failed os.replace leaves no temp file and the old target intact
14. :808-813  a failed write leaves no temp file and the old target intact
15. :804      a failed os.open creates nothing
16. :814-823  a PermissionError past the replace budget raises into the cleanup
17. :60-64    unserialisable data leaves the target and directory untouched

Seams: jsonstore.time is replaced by a fixed clock; events.record is replaced so no
event store is written; config.os.replace, config.os.fdopen and config._REPLACE_BUDGET
are monkeypatched for one test each. Every file lives under tmp_path. No subprocess,
no socket, no real home, no ~/.claude.
"""

import os

import pytest

from claude_sessions import config, events, jsonstore, paths

STAMP = 1_700_000_000


class _Clock:
    def time(self):
        return STAMP


@pytest.fixture(autouse=True)
def no_events(monkeypatch):
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()
    yield
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(jsonstore, 'time', _Clock())


def _key(path):
    return os.path.abspath(str(path))


def _tmp_files(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith('.tmp'))


@pytest.mark.parametrize('name, encoded', [
    ('C:\\Users\\mab\\proj', 'C--Users-mab-proj'),
    ('/home/u/p.x', '-home-u-p-x'),
    ('proj/', 'proj-'),
    ('a/b\\c', 'a-b-c'),
    ('..', '--'),
    ('', ''),
    ('caf\u00e9', 'caf-'),
    ('\u65e5\u672c', '--'),
    ('\\\\server\\share\\P', '--server-share-P'),
], ids=['drive', 'posix', 'trailing-sep', 'mixed-sep', 'dotdot', 'empty',
        'accent', 'cjk', 'unc'])
def test_encode_component_follows_the_claude_code_rule(name, encoded):
    assert paths.encode_component(name) == encoded


@pytest.mark.parametrize('bad', [None, 5, ['x']])
def test_encode_component_refuses_a_non_string_with_a_type_error(bad):
    with pytest.raises(TypeError):
        paths.encode_component(bad)


def test_resolve_dir_treats_blank_and_nul_input_as_unusable(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert paths.resolve_dir('\t \n') == ''
    assert paths.resolve_dir('a\x00b') == ''


def test_resolve_dir_strips_a_trailing_separator_and_resolves_dotdot(tmp_path, monkeypatch):
    sub = tmp_path / 'sub'
    sub.mkdir()
    monkeypatch.chdir(sub)
    assert paths.resolve_dir(str(sub) + os.sep) == os.path.abspath(str(sub))
    assert paths.resolve_dir('..') == os.path.abspath(str(tmp_path))


def test_resolve_dir_accepts_a_unicode_directory_name(tmp_path, monkeypatch):
    d = tmp_path / 'caf\u00e9'
    d.mkdir()
    monkeypatch.chdir(tmp_path)
    assert paths.resolve_dir('caf\u00e9') == os.path.abspath(str(d))


def test_resolve_dir_expands_a_variable_and_the_home_directory_inside_tmp(tmp_path, monkeypatch):
    target = tmp_path / 'target'
    target.mkdir()
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('ARCHEUS_T1838_PROBE', str(target))
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    assert paths.resolve_dir('$ARCHEUS_T1838_PROBE') == os.path.abspath(str(target))
    assert paths.resolve_dir('~') == os.path.abspath(str(home))


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/paths.py:23 (raw.strip on a non-str '
                          'request value; caller gui_api.py:3210 passes body.get(path))')
def test_resolve_dir_answers_a_non_string_body_value_with_empty():
    assert paths.resolve_dir(5) == ''
    assert paths.resolve_dir(['x']) == ''


def test_load_with_expect_none_accepts_any_top_level_type(tmp_path, clock):
    present = tmp_path / 'any.json'
    present.write_text('[1, 2]', encoding='utf-8')
    assert jsonstore.load(str(present), [], expect=None) == [1, 2]
    assert jsonstore.load(str(present), {'d': 1}, expect=None) == [1, 2]


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/jsonstore.py:35-36 (default = expect() '
                          'runs before the expect-is-None guard at :51)')
def test_load_with_expect_none_and_no_default_returns_none_not_a_crash(tmp_path, clock):
    assert jsonstore.load(str(tmp_path / 'absent.json'), expect=None) is None


def test_load_with_expect_list_and_no_default_starts_empty(tmp_path, clock):
    assert jsonstore.load(str(tmp_path / 'absent.json'), expect=list) == []


def test_non_container_default_comes_back_as_itself(tmp_path, clock):
    assert jsonstore.load(str(tmp_path / 'absent.json'), 'fallback', expect=str) == 'fallback'


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: claude_sessions/jsonstore.py:67-69 (_copy is dict(default), '
                      'a shallow copy, so a nested value of the caller default is shared)')
def test_nested_mutation_of_a_loaded_default_does_not_reach_the_caller_default(tmp_path, clock):
    default = {'items': {'n': 0}}
    got = jsonstore.load(str(tmp_path / 'absent.json'), default, expect=dict)
    got['items']['n'] = 5
    assert default == {'items': {'n': 0}}


def test_a_directory_at_the_path_is_unreadable_not_corrupt(tmp_path, clock):
    p = tmp_path / 'state.json'
    p.mkdir()
    assert jsonstore.load(str(p), {'a': 1}, expect=dict) == {'a': 1}
    assert _key(p) in jsonstore.unreadable
    assert _key(p) not in jsonstore.last_corruption
    assert p.is_dir()


def test_an_absent_or_good_read_after_an_os_error_clears_the_unreadable_mark(tmp_path, clock):
    p = tmp_path / 'state.json'
    p.mkdir()
    jsonstore.load(str(p), expect=dict)
    assert _key(p) in jsonstore.unreadable

    p.rmdir()
    assert jsonstore.load(str(p), expect=dict) == {}
    assert _key(p) not in jsonstore.unreadable

    p.mkdir()
    jsonstore.load(str(p), expect=dict)
    p.rmdir()
    p.write_text('{"ok": 1}', encoding='utf-8')
    assert jsonstore.load(str(p), expect=dict) == {'ok': 1}
    assert _key(p) not in jsonstore.unreadable


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/jsonstore.py:47-50 (the corrupt branch '
                          'returns without clearing the unreadable mark set at :44-46; '
                          'config.save_settings at config.py:843 then refuses to write)')
def test_a_corrupt_read_clears_an_earlier_unreadable_mark(tmp_path, clock):
    p = tmp_path / 'state.json'
    p.mkdir()
    jsonstore.load(str(p), expect=dict)
    assert _key(p) in jsonstore.unreadable

    p.rmdir()
    p.write_text('{"half": ', encoding='utf-8')
    jsonstore.load(str(p), expect=dict)
    assert _key(p) in jsonstore.last_corruption
    assert _key(p) not in jsonstore.unreadable


def test_quarantine_takes_fresh_suffixes_and_keeps_every_earlier_file(tmp_path, clock):
    p = tmp_path / 'state.json'
    base = str(tmp_path / ('state.json.corrupt-%d' % STAMP))
    (tmp_path / ('state.json.corrupt-%d' % STAMP)).write_text('old-a', encoding='utf-8')
    (tmp_path / ('state.json.corrupt-%d-1' % STAMP)).write_text('old-b', encoding='utf-8')

    p.write_text('{"new": ', encoding='utf-8')
    dest = jsonstore._quarantine(str(p))
    assert dest == base + '-2'
    assert (tmp_path / ('state.json.corrupt-%d' % STAMP)).read_text(encoding='utf-8') == 'old-a'
    assert (tmp_path / ('state.json.corrupt-%d-1' % STAMP)).read_text(encoding='utf-8') == 'old-b'
    with open(dest, encoding='utf-8') as f:
        assert f.read() == '{"new": '


def test_save_writes_the_file_and_leaves_no_temp_file(tmp_path):
    target = tmp_path / 's.json'
    assert jsonstore.save(str(target), {'a': 1}) is True
    assert jsonstore.load(str(target), expect=dict) == {'a': 1}
    assert _tmp_files(tmp_path) == []


def test_a_failed_replace_leaves_no_temp_file_and_the_old_target_intact(tmp_path, monkeypatch):
    target = tmp_path / 's.json'
    target.write_text('{"old": 1}', encoding='utf-8')

    def refuse(src, dst):
        raise OSError(5, 'synthetic replace failure')
    monkeypatch.setattr(config.os, 'replace', refuse)

    assert jsonstore.save(str(target), {'new': 2}) is False
    assert _tmp_files(tmp_path) == []
    assert target.read_text(encoding='utf-8') == '{"old": 1}'


def test_a_failed_write_leaves_no_temp_file_and_the_old_target_intact(tmp_path, monkeypatch):
    target = tmp_path / 's.json'
    target.write_text('{"old": 1}', encoding='utf-8')
    real_fdopen = os.fdopen

    class _FailingWrite:
        def __init__(self, f):
            self._f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()
            return False

        def write(self, text):
            raise OSError(28, 'synthetic disk full')
    monkeypatch.setattr(config.os, 'fdopen', lambda fd, *a, **k: _FailingWrite(real_fdopen(fd, *a, **k)))

    assert jsonstore.save(str(target), {'new': 2}) is False
    assert _tmp_files(tmp_path) == []
    assert target.read_text(encoding='utf-8') == '{"old": 1}'


def test_a_failed_temp_create_leaves_nothing_behind(tmp_path, monkeypatch):
    target = tmp_path / 's.json'

    def refuse(*a, **k):
        raise OSError(13, 'synthetic create failure')
    monkeypatch.setattr(config.os, 'open', refuse)

    assert jsonstore.save(str(target), {'new': 2}) is False
    assert _tmp_files(tmp_path) == []
    assert not target.exists()


def test_replace_refused_past_its_budget_raises_into_the_cleanup(tmp_path, monkeypatch):
    target = tmp_path / 's.json'
    target.write_text('{"old": 1}', encoding='utf-8')

    def locked(src, dst):
        raise PermissionError(13, 'synthetic reader holds target')
    monkeypatch.setattr(config.os, 'replace', locked)
    monkeypatch.setattr(config, '_REPLACE_BUDGET', 0.0)

    assert jsonstore.save(str(target), {'new': 2}) is False
    assert _tmp_files(tmp_path) == []
    assert target.read_text(encoding='utf-8') == '{"old": 1}'


def test_unserialisable_data_never_touches_the_target_or_the_directory(tmp_path):
    target = tmp_path / 's.json'
    target.write_text('{"old": 1}', encoding='utf-8')
    try:
        ok = jsonstore.save(str(target), {'bad': object()})
    except TypeError:
        ok = None
    assert ok is not True
    assert _tmp_files(tmp_path) == []
    assert target.read_text(encoding='utf-8') == '{"old": 1}'
