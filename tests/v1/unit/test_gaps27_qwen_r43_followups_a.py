"""T-1965 (P20): the round-43 follow-ups from the Qwen review, one group per item.

Items 1, 3 to 8 fail on the code they were written against and pass after the fix.
Item 2 is a passing pin: the reviewed premise does not hold, because inspect() only
opens the file (mode=ro, query_only) and the first read of the header is already inside
each caller's guarded region.

Seams: every file lives under tmp_path, env and module attributes go through monkeypatch,
the hook stdin is a TextIOWrapper over bytes, and the CLI, the account hooks and the
editor are faked. No subprocess, no socket, no real home.
"""

import io
import json
import os
import sqlite3
import sys

import pytest

from archeus.core import memory_export as M
from archeus.core import homes
from archeus.infra.db import backup, connection
from claude_sessions import config, gui_api, hooks, memhub, outputstyles, plugins
from claude_sessions import testfilter_hook as tf
from claude_sessions.store import _DEVICE_NAMES

BOM = b'\xef\xbb\xbf'


def _bash(command):
    return json.dumps({'tool_input': {'command': command}}, ensure_ascii=False).encode('utf-8')


def _stdin(monkeypatch, raw, encoding):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding=encoding))


def _rewritten(capsys):
    return json.loads(capsys.readouterr().out)['hookSpecificOutput']['updatedInput']['command']


# 1. testfilter_hook reads its payload as UTF-8 bytes, like the other hooks.

def test_non_ascii_path_survives_a_cp1252_locale_stream(monkeypatch, capsys):
    _stdin(monkeypatch, _bash('python -m pytest tests/café/'), 'cp1252')
    assert tf.main() == 0
    assert 'tests/café/' in _rewritten(capsys)


def test_a_path_with_a_byte_cp1252_cannot_decode_is_still_rewritten(monkeypatch, capsys):
    _stdin(monkeypatch, _bash('python -m pytest tests/Łódź/'), 'cp1252')
    assert tf.main() == 0
    assert 'tests/Łódź/' in _rewritten(capsys)


def test_a_bom_prefixed_payload_is_rewritten(monkeypatch, capsys):
    _stdin(monkeypatch, BOM + _bash('python -m pytest tests/a'), 'utf-8')
    assert tf.main() == 0
    assert 'python -m pytest tests/a 2>&1' in _rewritten(capsys)


# 2. Pins: the friendly message is produced for a non-SQLite file (passes today).

def test_inspect_only_opens_a_non_sqlite_file_and_the_first_read_raises(tmp_path):
    path = tmp_path / 'archeus.db'
    path.write_bytes(b'garbage' * 512)
    conn = connection.inspect(str(path))
    try:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute('SELECT name FROM sqlite_master').fetchall()
    finally:
        conn.close()


def test_export_of_a_non_sqlite_file_says_so_and_writes_nothing(tmp_path, monkeypatch, capsys):
    path = tmp_path / 'archeus.db'
    path.write_bytes(b'garbage' * 512)
    out = tmp_path / 'export.md'
    monkeypatch.setattr(connection, 'db_path', lambda: str(path))
    assert M.export('pj', str(out)) == 1
    assert 'not a readable Archeus database' in capsys.readouterr().err
    assert not out.exists()


# 3. outputstyles._slug: Windows reads the first dot-component, and '.md' is appended later.

@pytest.mark.parametrize('name, slug', [
    ('nul.md', 'nul-style.md'),
    ('CON.txt', 'CON-style.txt'),
    ('plain.md', 'plain.md'),
])
def test_a_device_name_with_an_extension_gets_the_style_suffix(name, slug):
    assert outputstyles._slug(name) == slug


@pytest.mark.parametrize('name', ['nul.md', 'CON.txt', 'lpt1.x.md'])
def test_the_file_a_style_is_saved_to_never_starts_with_a_device_name(name):
    filename = outputstyles._slug(name) + '.md'
    assert filename.split('.')[0].rstrip(' .').upper() not in _DEVICE_NAMES


# 4. homes._spellings: the empty-HOME guard covers only the current user's '~'.

def test_a_named_user_home_expands_even_when_the_current_home_is_empty(monkeypatch):
    real = os.path.expanduser

    def fake(p):
        if p == '~':
            return ''
        if p.startswith('~other'):
            return '/users/other' + p[len('~other'):]
        return real(p)

    monkeypatch.setattr(os.path, 'expanduser', fake)
    assert '/users/other/proj' in homes._spellings('~other/proj')


def test_a_bare_tilde_under_an_empty_home_is_left_unexpanded(monkeypatch):
    real = os.path.expanduser
    monkeypatch.setattr(os.path, 'expanduser', lambda p: '' if p == '~' else real(p))
    assert homes._spellings('~') == ['~']


# 5. api_open_editor: an empty or blank name is refused, not opened as the working directory.

@pytest.mark.parametrize('name', ['', '   '])
def test_open_editor_refuses_an_empty_file_name(monkeypatch, name):
    opened = []
    monkeypatch.setattr(config, 'open_in_editor', lambda p: opened.append(p) or True)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_open_editor(None, {'file': name})
    assert opened == []


def test_open_editor_passes_a_real_file_name_through(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(config, 'open_in_editor', lambda p: opened.append(p) or True)
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(tmp_path), 'tmp-root', None)])
    target = str(tmp_path / 'notes.md')
    assert gui_api.api_open_editor(None, {'file': target}) == {'ok': True}
    assert opened == [os.path.abspath(target)]


# 6. backup: the scratch cleanup never hides the error that made the backup fail.

def test_a_failed_snapshot_reports_its_own_error_when_the_scratch_cannot_be_removed(
        tmp_path, monkeypatch):
    class Dead:
        def backup(self, target):
            raise sqlite3.OperationalError('disk I/O error')

    real_remove = os.remove

    def remove(p):
        if str(p).endswith('.tmp'):
            raise PermissionError('locked')
        real_remove(p)

    monkeypatch.setattr(backup.os, 'remove', remove)
    with pytest.raises(sqlite3.OperationalError, match='disk I/O error'):
        backup.backup(Dead(), str(tmp_path / 'bk' / 'daily.db'))


# 7. remove_marketplace: a non-string name is refused like add_marketplace refuses it.

@pytest.mark.parametrize('name', [5, ['x'], {'a': 1}])
def test_a_non_string_marketplace_name_is_refused_without_calling_the_cli(monkeypatch, name):
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, 'ok'))
    assert plugins.remove_marketplace(name) == (False, 'not a marketplace name')
    assert calls == []


# 8. The per-project and global flag setters report a failed settings write.

@pytest.fixture
def unsaved(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'save_settings', lambda s: False)
    monkeypatch.setattr(hooks, 'across_accounts', lambda *a, **k: None)


@pytest.mark.parametrize('call', [
    lambda: memhub.set_prompt_hook('enc', True),
    lambda: memhub.set_worklog('enc', True),
    lambda: memhub.set_auto_memory('enc', True),
    lambda: memhub.set_memory_rules(True),
], ids=['prompt_hook', 'worklog', 'auto_memory', 'memory_rules'])
def test_a_failed_settings_write_is_reported_as_failure(unsaved, call):
    assert call() is False


def test_a_saved_flag_reports_its_new_state(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'save_settings', lambda s: True)
    assert memhub.set_worklog('enc', False) is False
    assert memhub.set_auto_memory('enc', True) is True
    assert memhub.set_memory_rules(True) is True
