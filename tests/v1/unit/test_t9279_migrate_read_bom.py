r"""`migrate._read()` must strip a UTF-8 BOM: a `.sql` that gains one put U+FEFF in
front of the splitter, so a comment-only migration refused every boot with
`MigrationError: unterminated statement`. Fixed by `encoding='utf-8-sig'`.
"""

from archeus.infra.db import connection, migrate

INIT = 'CREATE TABLE alpha (id TEXT PRIMARY KEY);\n'
BOM = b'\xef\xbb\xbf'                                          # the UTF-8 BOM, as bytes


# ── rigs (copied from test_gaps3_infra_db_migrate.py, not imported) ─────────


def _dir(tmp_path, name, files):
    """A private migrations directory; every file's BYTES are written verbatim, so
    the bytes the codec is asked to decode are the ones this file says (a BOM cannot
    be expressed through `sql.encode('utf-8')`, which is what the sibling rig does)."""
    d = tmp_path / name
    d.mkdir()
    for fname, data in files.items():
        (d / fname).write_bytes(data)
    return str(d)


def _db(request, tmp_path, name='db.sqlite'):
    """The real write connection (infra.db.connection.connect), closed after the
    test, on a file under tmp_path."""
    conn = connection.connect(str(tmp_path / name))
    request.addfinalizer(conn.close)
    return conn


# ── the pinned defect ───────────────────────────────────────────────────────

def test_a_bommed_migration_still_applies(request, tmp_path):
    d = _dir(tmp_path, 'bom', {'0001_a.sql': BOM + INIT.encode('utf-8')})
    conn = _db(request, tmp_path)
    assert migrate.migrate(conn, directory=d) == 1
    assert migrate.version(conn) == 1
    assert conn.execute('SELECT * FROM alpha').fetchone() is None

    # probe 2, folded in: the signature is gone before the splitter ever sees it.
    p = tmp_path / 'bom' / '0001_a.sql'
    assert migrate.statements(migrate._read(p))[0].startswith('CREATE')
    assert '\ufeff' not in migrate._read(p)


def test_a_bommed_comment_only_migration_still_commits_nothing(request, tmp_path):
    """The shape in which the BOM really does refuse the boot, and the evidence that
    the card's consequence is not hypothetical. A file with NO semicolon never leaves
    the splitter's buffer, so its first character is what the comment-residue test
    looks at: `'\ufeff-- nothing to apply here\n'.strip()` does NOT begin with `--`
    (Python's `str.strip` does not treat U+FEFF as whitespace) and
    `sqlite3.complete_statement` answers False for it, so the residue is "not all
    comments" -> `MigrationError('unterminated statement: ...')` -> every start of the
    node fails on a file that looks exactly like the one that used to work. This probe
    fails before the codec change and is a permanent guard after it."""
    d = _dir(tmp_path, 'bomcomment', {'0001_note.sql': BOM + b'-- nothing to apply here\n'})
    p = tmp_path / 'bomcomment' / '0001_note.sql'
    assert '\ufeff' not in migrate._read(p)
    assert migrate.statements(migrate._read(p)) == []
    conn = _db(request, tmp_path)
    assert migrate.migrate(conn, directory=d) == 1
    assert migrate.version(conn) == 1
    assert conn.in_transaction is False


# ── green regression guards ─────────────────────────────────────────────────


def test_a_plain_migration_reads_byte_for_byte(tmp_path):
    """`utf-8-sig` is plain UTF-8 that ALSO eats a leading BOM: a file without one
    decodes to exactly the same text before and after the change, trailing newline
    included. Newline translation is `open`'s business, not the codec's, and is
    unchanged either way — the codec only decides how bytes become characters."""
    _dir(tmp_path, 'plain', {'0001_a.sql': INIT.encode('utf-8')})
    p = tmp_path / 'plain' / '0001_a.sql'
    assert migrate._read(p) == INIT


def test_the_shipped_migrations_carry_no_signature():
    """The cheapest permanent guard against this class of bug: no `.sql` in the REAL
    MIGRATIONS_DIR may begin with U+FEFF. Read-only over the shipped tree — no
    tmp_path fixture, no subset."""
    for _version, name, sql in migrate.migrations():
        assert not sql.startswith('\ufeff'), '%s begins with a UTF-8 BOM' % name
        assert sql == sql.lstrip('\ufeff'), '%s carries a U+FEFF signature' % name


def test_a_comment_only_migration_still_commits_nothing(request, tmp_path):
    """The arm a codec change could most easily break: for a comment-only file the
    FIRST character is the difference between 'all comments' and 'not all comments'
    in the residue test. The empty step is dropped, and an empty step still advances
    `user_version` and commits."""
    d = _dir(tmp_path, 'comment', {'0001_note.sql': b'-- nothing to apply here\n'})
    p = tmp_path / 'comment' / '0001_note.sql'
    assert migrate.statements(migrate._read(p)) == []
    conn = _db(request, tmp_path)
    assert migrate.migrate(conn, directory=d) == 1
    assert migrate.version(conn) == 1
    assert conn.in_transaction is False
