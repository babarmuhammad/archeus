"""T-1486: gap probes for discovery._home_warning (archeus/infra/discovery.py 163-188).

Ranked, fail-closed first: the unreadable-ACL short circuits, then the broad-principal
warnings and their wording, then the walk up to the nearest existing folder. The reader is
a fake standing in for isolation.WindowsBoundary; every path lives under tmp_path.

Dropped: discovery.py:181-186 with a principal missing from BROAD_PRINCIPALS, because
broad_writer and broad_reader return only BROAD_PRINCIPALS members by contract
(isolation.py:1990); and discovery.py:158-160 (the real WindowsBoundary never writes), because
that needs a live Windows DACL and a fake would not show it.
"""

import os

from archeus.infra import discovery

EVERY = 'S-1-1-0'
USERS = 'S-1-5-32-545'
AUTH = 'S-1-5-11'


class Reader:
    def __init__(self, writes=None, reads=None, raise_for=()):
        self.writes, self.reads, self.raise_for = writes or {}, reads or {}, set(raise_for)
        self.asked = []

    def broad_writer(self, path):
        return self._answer('write', self.writes, path)

    def broad_reader(self, path):
        return self._answer('read', self.reads, path)

    def _answer(self, kind, table, path):
        from archeus.node.isolation import IsolationUnavailable
        self.asked.append((kind, path))
        if (kind, path) in self.raise_for:
            raise IsolationUnavailable('dacl_unreadable', 'winerror=5')
        return table.get(path)


def run(monkeypatch, reader, home, token=None):
    monkeypatch.setattr(discovery, '_home_dacl', lambda: reader)
    return discovery._home_warning(str(home), token)


def touch(path):
    path.write_text('x')
    return str(path)


def test_an_unreadable_home_acl_returns_at_once_and_never_reads_the_token(monkeypatch, tmp_path):
    token = touch(tmp_path / 'local-token')
    r = Reader(raise_for={('write', str(tmp_path))})
    msg = run(monkeypatch, r, tmp_path, token)
    assert msg.startswith('the ACL of ARCHEUS_HOME %s could not be read' % tmp_path)
    assert all(path != token for _, path in r.asked)


def test_a_broad_home_returns_before_the_token_is_read(monkeypatch, tmp_path):
    token = touch(tmp_path / 'local-token')
    r = Reader(writes={str(tmp_path): AUTH}, reads={token: USERS})
    msg = run(monkeypatch, r, tmp_path, token)
    assert 'can be written by Authenticated Users' in msg
    assert all(path != token for _, path in r.asked)


def test_an_unreadable_token_acl_is_its_own_warning_naming_the_token(monkeypatch, tmp_path):
    token = touch(tmp_path / 'local-token')
    r = Reader(raise_for={('write', token)})
    msg = run(monkeypatch, r, tmp_path, token)
    assert msg.startswith('the ACL of the local token %s could not be read' % token)


def test_a_writable_token_names_the_token_path_and_its_principal(monkeypatch, tmp_path):
    token = touch(tmp_path / 'local-token')
    r = Reader(writes={token: USERS})
    msg = run(monkeypatch, r, tmp_path, token)
    assert msg == ('the local token %s can be written by Users (%s), so any signed-in user of '
                   'this machine can change Core\'s database, run/ and worktrees; move '
                   'ARCHEUS_HOME to a folder under your user profile' % (token, USERS))


def test_the_harm_text_names_the_database_for_a_write_and_the_token_for_a_read(monkeypatch,
                                                                              tmp_path):
    msg = run(monkeypatch, Reader(writes={str(tmp_path): AUTH}), tmp_path)
    assert "change Core's database, run/ and worktrees" in msg
    msg = run(monkeypatch, Reader(reads={str(tmp_path): EVERY}), tmp_path)
    assert "read Core's full-scope local token" in msg


def test_a_home_whose_writer_is_clean_but_whose_reader_raises_is_the_unreadable_message(
        monkeypatch, tmp_path):
    r = Reader(raise_for={('read', str(tmp_path))})
    msg = run(monkeypatch, r, tmp_path)
    assert msg.startswith('the ACL of ARCHEUS_HOME %s could not be read' % tmp_path)


def test_an_existing_home_folder_is_judged_itself_not_its_parent(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    r = Reader()
    assert run(monkeypatch, r, home) is None
    assert r.asked == [('write', str(home)), ('read', str(home))]


def test_a_home_that_is_a_file_is_judged_by_its_parent_folder(monkeypatch, tmp_path):
    f = tmp_path / 'not-a-folder'
    f.write_text('x')
    r = Reader()
    assert run(monkeypatch, r, f) is None
    assert r.asked == [('write', str(tmp_path)), ('read', str(tmp_path))]


def test_an_empty_token_string_is_treated_as_absent(monkeypatch, tmp_path):
    r = Reader()
    assert run(monkeypatch, r, tmp_path, token='') is None
    assert r.asked == [('write', str(tmp_path)), ('read', str(tmp_path))]


def test_the_walk_stops_at_the_filesystem_root_when_nothing_exists(monkeypatch, tmp_path):
    monkeypatch.setattr(os.path, 'isdir', lambda p: False)
    missing = tmp_path / 'a' / 'b' / 'c'
    root = os.path.splitdrive(os.path.abspath(str(missing)))[0] + os.sep
    r = Reader()
    assert run(monkeypatch, r, missing) is None
    assert r.asked == [('write', root), ('read', root)]
