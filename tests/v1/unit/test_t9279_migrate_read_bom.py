from archeus.infra.db import connection, migrate

INIT = 'CREATE TABLE alpha (id TEXT PRIMARY KEY);\n'
BOM = b'\xef\xbb\xbf'


def _dir(tmp_path, name, files):
    d = tmp_path / name
    d.mkdir()
    for fname, data in files.items():
        (d / fname).write_bytes(data)
    return str(d)


def _db(request, tmp_path):
    conn = connection.connect(str(tmp_path / 'db.sqlite'))
    request.addfinalizer(conn.close)
    return conn


def test_a_bommed_migration_still_applies(request, tmp_path):
    d = _dir(tmp_path, 'bom', {'0001_a.sql': BOM + INIT.encode('utf-8')})
    conn = _db(request, tmp_path)
    assert migrate.migrate(conn, directory=d) == 1
    assert conn.execute('SELECT * FROM alpha').fetchone() is None


def test_a_bommed_comment_only_migration_still_commits_nothing(request, tmp_path):
    # str.strip() keeps U+FEFF, so the comment residue was "not all comments" and
    # every boot refused with "unterminated statement"
    d = _dir(tmp_path, 'bomcomment', {'0001_note.sql': BOM + b'-- nothing to apply here\n'})
    conn = _db(request, tmp_path)
    assert migrate.migrate(conn, directory=d) == 1
    assert migrate.version(conn) == 1
    assert conn.in_transaction is False


def test_a_plain_migration_reads_unchanged(tmp_path):
    _dir(tmp_path, 'plain', {'0001_a.sql': INIT.encode('utf-8')})
    assert migrate._read(tmp_path / 'plain' / '0001_a.sql') == INIT
