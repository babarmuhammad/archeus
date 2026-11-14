"""T-1808: round-27 gap probes for claude_sessions/ccsettings.py, worktree pv20-fxq8.

Source slice: read() (ccsettings.py ~:138-150, via hooks._load), write() (:204-225),
_set_path/_del_path (:146-200), and the file layer they rest on: hooks._load and
hooks._save (hooks.py:748-758), jsonstore.load (jsonstore.py:30-57) and
config.write_atomic (config.py:778-834).

Probes, each docstring names the lines it leans on:
 1. jsonstore.py:44-46      a non-UTF-8 settings file is quarantined, not erased (passes)
 2. jsonstore.py:33-35, :50 a zero-byte settings file is treated as corrupt and moved aside (passes)
 3. jsonstore.py:33         a UTF-8 BOM is read through utf-8-sig, no quarantine (passes)
 4. config.py:808-818       CRLF settings read and rewritten keep every key (passes)
 5. config.py:836-837       non-ASCII values survive the escaped JSON round trip (passes)
 6. ccsettings.py:224-225   a nested write keeps unknown keys, hooks and sibling permissions (passes)
 7. ccsettings.py:215-219   clearing one nested key keeps siblings, prunes only an emptied block (passes)
 8. ccsettings.py:146-148   a null block is replaced by the nested write (passes)
 9. hooks.py:754, config.py:840-843  a settings file that cannot be read stays untouched by read (passes)
10. ccsettings.py:204-225   the same unreadable file, then write: the user's keys are erased (STRICT XFAIL)
11. ccsettings.py:215, :251-257, :258-262  an empty list or object is stored, not cleared (STRICT XFAIL)
12. ccsettings.py:204-225   a write into a missing account directory creates it and the key (passes)
13. jsonstore.py:44-57, ccsettings.py:224  a top-level list file is quarantined on write and only the new key lands (passes)

Seams: builtins.open is wrapped for the one settings path under test (the same
seam config's gaps26 probe uses); os.open and os.replace are left real so the
atomic writer runs for real. Every path is under tmp_path, and harness.Sandbox
repoints the config root before any entrypoint can reach the host.
"""

import builtins
import errno
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import ccsettings, events  # noqa: E402


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    d = tmp_path / 'cfg'
    d.mkdir()
    return d


def _path(acct):
    return os.path.join(str(acct), 'settings.json')


def _file(acct):
    with open(_path(acct), encoding='utf-8') as f:
        return json.load(f)


def _quarantined(acct):
    return [p for p in acct.iterdir() if p.name.startswith('settings.json.corrupt-')]


def _deny_reads_of(monkeypatch, path):
    real_open = builtins.open

    def deny(file, mode='r', *a, **k):
        if 'r' in mode and '+' not in mode and os.fspath(file) == path:
            raise PermissionError(errno.EACCES, 'synthetic lock', path)
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, 'open', deny)


def test_non_utf8_settings_is_moved_aside_and_read_gives_empty(acct, monkeypatch):
    """jsonstore.py:44-46 and :50. Bytes that are not UTF-8 raise inside the
    `except Exception` arm, which quarantines the file; read() then returns {}."""
    raw = b'{"theme": "caf\xe9"}'
    (acct / 'settings.json').write_bytes(raw)
    assert ccsettings.read(str(acct)) == {}
    kept = _quarantined(acct)
    assert len(kept) == 1
    assert kept[0].read_bytes() == raw


def test_zero_byte_settings_is_quarantined_and_a_write_still_lands(acct):
    """jsonstore.py:33-35 and :50. An empty file does not parse, so it is moved
    aside like any corrupt file (not treated as absent). The write that follows
    creates a fresh file holding only the new key."""
    (acct / 'settings.json').write_bytes(b'')
    assert ccsettings.read(str(acct)) == {}
    ok, msg = ccsettings.write('theme', 'dark', str(acct))
    assert (ok, msg) == (True, 'set theme')
    assert _file(acct) == {'theme': 'dark'}
    assert len(_quarantined(acct)) == 1


def test_utf8_bom_settings_reads_every_key_without_quarantine(acct):
    """jsonstore.py:33 opens with utf-8-sig, which strips a leading BOM. A file
    Windows editors saved with a BOM is an ordinary settings file, not a fault."""
    body = json.dumps({'effortLevel': 'high', 'theme': 'dark'})
    (acct / 'settings.json').write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    assert ccsettings.read(str(acct)) == {'effortLevel': 'high', 'theme': 'dark'}
    assert _quarantined(acct) == []


def test_crlf_settings_round_trip_keeps_every_key(acct):
    """config.py:808-818 writes text with newline='' and json.dumps emits LF, so
    the rewritten file is plain JSON. A CRLF source is valid JSON and must not
    lose keys on a nested write."""
    body = '{\r\n  "theme": "dark",\r\n  "permissions": {\r\n    "allow": ["Bash(ls)"]\r\n  }\r\n}\r\n'
    (acct / 'settings.json').write_bytes(body.encode('utf-8'))
    ok, msg = ccsettings.write('permissions.defaultMode', 'plan', str(acct))
    assert (ok, msg) == (True, 'set permissions.defaultMode')
    assert _file(acct) == {'theme': 'dark',
                           'permissions': {'allow': ['Bash(ls)'], 'defaultMode': 'plan'}}


def test_non_ascii_value_survives_the_escaped_json_round_trip(acct):
    """config.py:836-837 writes json.dumps output, which escapes non-ASCII. The
    value written must read back byte-for-byte equal, not as mojibake."""
    value = 'Ñandú — тема'
    ok, msg = ccsettings.write('theme', value, str(acct))
    assert ok, msg
    assert ccsettings.read(str(acct)) == {'theme': value}


def test_nested_write_keeps_unknown_keys_hooks_and_sibling_permissions(acct):
    """ccsettings.py:224-225 read-modify-writes one dotted key. Keys outside
    SCHEMA (a future key, a hand-written hook, permissions.allow, env) are not
    part of the schema and must come back exactly as they were."""
    seed = {
        'futureKey': {'nested': [1, 2, {'x': None}]},
        'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'echo done'}]}]},
        'permissions': {'allow': ['Read'], 'deny': ['Bash(rm -rf *)']},
        'env': {'FOO': 'bar'},
    }
    (acct / 'settings.json').write_text(json.dumps(seed), encoding='utf-8')
    ok, msg = ccsettings.write('permissions.defaultMode', 'acceptEdits', str(acct))
    assert ok, msg
    expected = json.loads(json.dumps(seed))
    expected['permissions']['defaultMode'] = 'acceptEdits'
    assert _file(acct) == expected


def test_clearing_one_nested_key_keeps_its_siblings_and_prunes_only_an_emptied_block(acct):
    """ccsettings.py:215-219 and _del_path (:173-184). Clearing defaultMode
    removes only that key while allow survives; the block is pruned only when
    it is left empty."""
    (acct / 'settings.json').write_text(json.dumps(
        {'permissions': {'allow': ['Read'], 'defaultMode': 'plan'}, 'theme': 'dark'}),
        encoding='utf-8')
    ok, msg = ccsettings.write('permissions.defaultMode', None, str(acct))
    assert (ok, msg) == (True, 'cleared permissions.defaultMode')
    assert _file(acct) == {'permissions': {'allow': ['Read']}, 'theme': 'dark'}
    (acct / 'settings.json').write_text(json.dumps(
        {'permissions': {'defaultMode': 'plan'}, 'theme': 'dark'}), encoding='utf-8')
    ok, msg = ccsettings.write('permissions.defaultMode', None, str(acct))
    assert (ok, msg) == (True, 'cleared permissions.defaultMode')
    assert _file(acct) == {'theme': 'dark'}


def test_null_block_is_replaced_by_a_nested_write(acct):
    """ccsettings.py:146-148 and :160-162. `permissions: null` is not a dict, so
    _get_path reports the key as unset, and _set_path builds a fresh block in its
    place. Nothing else in the file is touched."""
    (acct / 'settings.json').write_text(json.dumps({'permissions': None, 'theme': 'dark'}),
                                        encoding='utf-8')
    assert ccsettings.read(str(acct)) == {'theme': 'dark'}
    ok, msg = ccsettings.write('permissions.defaultMode', 'plan', str(acct))
    assert (ok, msg) == (True, 'set permissions.defaultMode')
    assert _file(acct) == {'permissions': {'defaultMode': 'plan'}, 'theme': 'dark'}


def test_unreadable_settings_reads_as_empty_and_is_left_on_disk(acct, monkeypatch):
    """hooks.py:754 -> jsonstore.py:39-41. A read that fails with an OS error
    gives the defaults and moves nothing; the file on disk is still the user's."""
    seed = json.dumps({'permissions': {'allow': ['Read']}, 'theme': 'dark'})
    (acct / 'settings.json').write_text(seed, encoding='utf-8')
    _deny_reads_of(monkeypatch, _path(acct))
    assert ccsettings.read(str(acct)) == {}
    assert _quarantined(acct) == []
    assert (acct / 'settings.json').read_text(encoding='utf-8') == seed


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: ccsettings.py:224-225 write() never consults '
                          'jsonstore.unreadable, so a settings file that could not be read '
                          'is rewritten from {} and every key but one is erased; config.py:843 '
                          'save_settings refuses the same case')
def test_write_after_an_unreadable_read_keeps_the_users_keys(acct, monkeypatch):
    """ccsettings.py:222-225 reads through hooks._load (hooks.py:754), which
    returns {} on a PermissionError (jsonstore.py:39-41). write() then saves
    {key: value} over the real file. The writer that config.py:843 guards with
    `jsonstore.unreadable` has no such guard here, so the write must refuse."""
    seed = {'permissions': {'allow': ['Read'], 'deny': ['Bash(rm -rf *)']}, 'theme': 'dark'}
    (acct / 'settings.json').write_text(json.dumps(seed), encoding='utf-8')
    _deny_reads_of(monkeypatch, _path(acct))
    ok, _msg = ccsettings.write('effortLevel', 'high', str(acct))
    assert ok is False
    assert _file(acct) == seed


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: ccsettings.py:215 clears only on None or "", so an empty '
                          'list or object is stored as a literal (_coerce :251-257 and :258-262 '
                          'return [] / {}); write() docstring says clearing REMOVES the key, '
                          'never writes a falsy value')
@pytest.mark.parametrize('key, empty', [('availableModels', []), ('env', {})])
def test_empty_list_or_object_clears_the_key_instead_of_pinning_it(acct, key, empty):
    """ccsettings.py:215-219. The docstring at write() says clearing removes the
    key and never writes a falsy value. An empty list or object reaches _coerce
    and is written: availableModels: [] tells Claude Code to restrict the model
    picker to nothing, which is not what 'no value' means."""
    (acct / 'settings.json').write_text(json.dumps({'theme': 'dark'}), encoding='utf-8')
    ok, msg = ccsettings.write(key, empty, str(acct))
    assert ok, msg
    assert key not in _file(acct)
    assert _file(acct) == {'theme': 'dark'}


def test_write_creates_a_missing_account_directory_and_the_key(tmp_path, monkeypatch):
    """config.py:808-810 ensures the directory, then the temp file and replace
    run as usual. A brand-new account dir gets exactly one key."""
    Sandbox(monkeypatch, tmp_path)
    fresh = tmp_path / 'brand' / 'new'
    ok, msg = ccsettings.write('theme', 'dark', str(fresh))
    assert (ok, msg) == (True, 'set theme')
    assert _file(fresh) == {'theme': 'dark'}


def test_top_level_list_is_quarantined_on_write_and_only_the_new_key_lands(acct):
    """jsonstore.py:44-57. A settings file that parses to a list fails the
    expect=dict check, so it is moved aside. The write then creates the file
    from {key: value}; the list stays available in the quarantine copy."""
    raw = '["theme", "dark"]'
    (acct / 'settings.json').write_text(raw, encoding='utf-8')
    ok, msg = ccsettings.write('effortLevel', 'low', str(acct))
    assert (ok, msg) == (True, 'set effortLevel')
    assert _file(acct) == {'effortLevel': 'low'}
    kept = _quarantined(acct)
    assert len(kept) == 1
    assert kept[0].read_text(encoding='utf-8') == raw
