"""T-1913 probes for archeus/core/homes.py, doctor.py and memory_export.py.

Passing probes pin the edge behaviour that is right today. Each strict xfail names a
source line where the code disagrees with its own docstring or with the brief's
premise (a check that raises must not crash the report, output carries no raw
control characters or secrets, an export leaves no partial file and does not write
unredacted text). Existing tests cover the scrub spellings, the render order and the
export round trip; these files do not repeat them.

Nothing here spawns a process, opens a socket or reads a real home: every path comes
from tmp_path and every env var is monkeypatched.
"""

import os
import sqlite3

import pytest

from archeus.core import doctor as doc
from archeus.core import memory_export as M
from archeus.core.execution import manager
from archeus.core.homes import Homes, scrub_text
from archeus.infra.db import Database, connection

HOME_ENV = ('HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH')


def good_hook(tmp_path):
    hook = tmp_path / 'hook.py'
    hook.write_text('x = 1\n', encoding='utf-8')
    return hook


def make_db(archeus_home):
    Database.open().close()
    return connection.db_path()


# ---------------------------------------------------------------- homes (passing)


def test_an_unset_home_env_leaves_a_tilde_home_matching_its_literal_spelling(monkeypatch):
    for name in HOME_ENV:
        monkeypatch.delenv(name, raising=False)
    homes = Homes(['~/acct'])
    assert scrub_text('~/acct/x', homes) == 'its home/x'


def test_a_registered_file_is_a_home_like_a_folder(tmp_path):
    accounts = tmp_path / 'accounts.json'
    accounts.write_text('{}', encoding='utf-8')
    assert scrub_text('read ' + str(accounts), Homes([str(accounts)])) == 'read its home'


def test_homes_nested_inside_another_home_are_both_scrubbed(tmp_path):
    outer = tmp_path / '.claude'
    inner = outer / 'work'
    homes = Homes([str(outer), str(inner)])
    out = scrub_text(str(inner / 'projects' / 'x'), homes)
    assert out.startswith('its home')
    assert str(inner) not in out and 'projects' in out


def test_a_duplicated_home_scrubs_exactly_like_one_copy(tmp_path):
    home = str(tmp_path / 'home')
    text = 'open ' + home + '/a and ' + home + '/b'
    assert scrub_text(text, Homes([home, home])) == scrub_text(text, Homes([home]))
    assert scrub_text(text, Homes([home, home])) == 'open its home/a and its home/b'


def test_a_trailing_separator_on_a_unc_home_is_the_same_home():
    homes = Homes(['\\\\server\\share\\acct\\'], platform='win32')
    assert scrub_text('\\\\server\\share\\acct\\x', homes) == 'its home\\x'


# ---------------------------------------------------------------- homes (xfail)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/homes.py:181-182 an empty HOME/USERPROFILE makes expanduser turn '~/acct' "
    "into the root-relative '/acct', so every '/acct' in free text is scrubbed as a home"))
def test_an_empty_home_env_does_not_turn_a_tilde_home_into_the_root(monkeypatch):
    for name in HOME_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('HOME', '')
    monkeypatch.setenv('USERPROFILE', '')
    assert scrub_text('/acct/notes', Homes(['~/acct'])) == '/acct/notes'


# ---------------------------------------------------------------- doctor (passing)


def test_no_database_is_bit_one_and_the_report_still_ends(
        archeus_home, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    assert doc.doctor() == doc.DOCTOR_DB
    out = capsys.readouterr().out
    assert 'FINDING no database at' in out and 'doctor: exit 1' in out


def test_a_missing_hook_and_no_database_combine_into_one_exit_code(
        archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(manager, 'HOOK', str(tmp_path / 'absent.py'))
    assert doc.doctor() == doc.DOCTOR_DB | doc.DOCTOR_HOOK == 17


def test_a_hook_with_a_syntax_error_is_bit_sixteen_not_a_crash(
        archeus_home, tmp_path, monkeypatch, capsys):
    make_db(archeus_home)
    bad = tmp_path / 'hook.py'
    bad.write_text('def (:\n', encoding='utf-8')
    monkeypatch.setattr(manager, 'HOOK', str(bad))
    assert doc.doctor() == doc.DOCTOR_HOOK
    assert 'the execution hook' in capsys.readouterr().out


def test_a_malformed_database_file_is_a_finding_and_the_hook_is_still_checked(
        archeus_home, tmp_path, monkeypatch, capsys):
    path = connection.db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'this is not a sqlite database' * 64)
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    assert doc.doctor() == doc.DOCTOR_DB
    out = capsys.readouterr().out
    assert 'cannot be read' in out and 'hook: ' in out


def test_a_healthy_database_and_hook_exit_zero(archeus_home, tmp_path, monkeypatch, capsys):
    make_db(archeus_home)
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    assert doc.doctor() == 0
    out = capsys.readouterr().out
    assert 'integrity ok' in out and 'doctor: nothing found' in out


def test_a_consumer_far_behind_the_head_is_bit_four(archeus_home, tmp_path, monkeypatch):
    path = make_db(archeus_home)
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO events (seq, id, type, at, actor_kind, actor_id, cause_chain, subject_kind,"
        " subject_id, workspace_id, visibility, payload) VALUES (1500, 'evt_head', 't',"
        " '2026-11-14T00:00:00.000Z', 'system', 'p', '[]', 'x', 'x', 'wsp', 'user', '{}')")
    conn.execute("INSERT INTO consumer_cursors (name, last_seq, updated_at)"
                 " VALUES ('slow', 0, '2026-11-14T00:00:00.000Z')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    assert doc.doctor() == doc.DOCTOR_LAG


# ---------------------------------------------------------------- doctor (xfail)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/doctor.py:69-73 only OSError and SyntaxError are caught around the hook "
    "read; a hook file that is not UTF-8 raises UnicodeDecodeError and aborts the report"))
def test_a_non_utf8_hook_is_a_finding_not_a_crash(archeus_home, tmp_path, monkeypatch):
    make_db(archeus_home)
    hook = tmp_path / 'hook.py'
    hook.write_bytes(b'\xff\xfe\x80 not utf-8\n')
    monkeypatch.setattr(manager, 'HOOK', str(hook))
    assert doc.doctor() == doc.DOCTOR_HOOK


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/doctor.py:32 and :36 print the db path from the environment verbatim; a "
    "control character in ARCHEUS_HOME reaches the terminal"))
def test_a_control_character_in_the_db_path_is_not_printed_raw(
        archeus_home, tmp_path, monkeypatch, capsys):
    odd = tmp_path / 'a\x1b[2Jb'
    monkeypatch.setattr(connection, 'db_path', lambda: str(odd / 'archeus.db'))
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    doc.doctor()
    assert '\x1b' not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/doctor.py:65 prints the sqlite error text verbatim; the module promises "
    "output of only ids, counts and paths, and a token in that text is not redacted"))
def test_a_secret_in_a_database_error_is_redacted_in_the_report(
        archeus_home, tmp_path, monkeypatch, capsys):
    make_db(archeus_home)
    key = 'sk-' + 'x' * 24

    class Broken:
        def execute(self, *_a, **_k):
            raise sqlite3.DatabaseError('leaked ' + key)

        def close(self):
            pass

    monkeypatch.setattr(connection, 'inspect', lambda path: Broken())
    monkeypatch.setattr(manager, 'HOOK', str(good_hook(tmp_path)))
    doc.doctor()
    assert key not in capsys.readouterr().out


# ---------------------------------------------------------------- memory_export (passing)


def test_an_existing_target_is_overwritten_whole(tmp_path):
    target = tmp_path / 'memory.md'
    target.write_text('old\nold\n', encoding='utf-8')
    M._write(str(target), 'new\n')
    assert target.read_bytes() == b'new\n'


def test_a_missing_parent_folder_is_created(tmp_path):
    target = tmp_path / 'new' / 'deep' / 'memory.md'
    M._write(str(target), 'x\n')
    assert target.read_bytes() == b'x\n'


def test_a_dot_dot_target_is_written_where_it_resolves(tmp_path):
    target = tmp_path / 'sub' / '..' / 'memory.md'
    M._write(str(target), 'x\n')
    assert (tmp_path / 'memory.md').read_bytes() == b'x\n'


def test_a_directory_target_raises_oserror_and_is_left_a_directory(tmp_path):
    target = tmp_path / 'memory.md'
    target.mkdir()
    with pytest.raises(OSError):
        M._write(str(target), 'x\n')
    assert target.is_dir()


# ---------------------------------------------------------------- memory_export (xfail)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/memory_export.py:63-65 a failed os.replace leaves FILE.tmp on disk with "
    "the full text; nothing removes it"))
def test_a_failed_write_leaves_no_tmp_file_behind(tmp_path):
    target = tmp_path / 'memory.md'
    target.mkdir()
    with pytest.raises(OSError):
        M._write(str(target), 'x\n')
    assert not (tmp_path / 'memory.md.tmp').exists()


def _item_with_source(ref_id):
    return {'id': 'ki_1', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'inferred', 'observed_at': None, 'supersedes_id': None,
            'source_kind': None, 'source_ref': {'kind': 'repository_inspection', 'id': ref_id},
            'anchors': [], 'purged': False}


_SOURCE_REASON = (
    "archeus/core/memory_export.py:51 the source ref id is written raw; the module says every "
    "text goes through redaction and the home-path scrub, and this line does neither")


@pytest.mark.xfail(strict=True, reason=_SOURCE_REASON)
def test_a_secret_source_ref_id_is_redacted(tmp_path):
    key = 'sk-' + 'x' * 24
    project = {'id': 'pj_1', 'name': 'Demo'}
    text = M.render(project, [_item_with_source(key)], Homes([], [], platform='win32'))
    assert key not in text


@pytest.mark.xfail(strict=True, reason=_SOURCE_REASON)
def test_a_home_path_source_ref_id_is_scrubbed(tmp_path):
    home = tmp_path / 'home'
    project = {'id': 'pj_1', 'name': 'Demo'}
    text = M.render(project, [_item_with_source(str(home / 'ri_01'))],
                    Homes([str(home)], platform='win32'))
    assert str(home) not in text


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/memory_export.py:53 anchors is iterated as given; a text anchor is split "
    "into one character per entry in the output"))
def test_a_text_anchor_is_written_whole(tmp_path):
    project = {'id': 'pj_1', 'name': 'Demo'}
    item = {'id': 'ki_1', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'inferred', 'observed_at': None, 'supersedes_id': None,
            'source_kind': None, 'source_ref': None, 'anchors': 'archeus/core', 'purged': False}
    assert 'anchors: archeus/core' in M.render(project, [item], Homes([], [], platform='win32'))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/memory_export.py:77 a database file that is not SQLite raises "
    "sqlite3.DatabaseError out of export(); doctor.py:64 handles the same file as a finding"))
def test_a_corrupt_database_is_a_nonzero_exit_and_writes_nothing(archeus_home, tmp_path):
    path = connection.db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'this is not a sqlite database' * 64)
    out = tmp_path / 'memory.md'
    assert M.export('pj_1', str(out)) != 0
    assert not out.exists()
