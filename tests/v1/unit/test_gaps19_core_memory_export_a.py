"""T-1616: the uncovered branches of archeus/core/memory_export.py (render and export).

tests/v1/unit/test_markdown_export.py already asserts the fixed order and the exact
text, the byte-identical rerun, the redaction, the empty project, the CONFIRMED and
unpurged filter (probes 2 to 5 of the card), the no-database refusal and one database
round trip. This file adds what that file does not: an unknown knowledge type, falsy
metadata and an empty text, a non-text anchor, a failed write that leaves the target
as it was, and export()'s exit code for an unknown project with the connection closed.

The database is the test's own ARCHEUS_HOME (the archeus_home fixture), the homes are
an empty Homes object, and nothing runs a process or touches the network.
"""

import sqlite3

import pytest

from archeus.cli import main as cli
from archeus.core import memory_export as M
from archeus.core.homes import Homes
from archeus.infra.db import Database, connection

HOMES = Homes([], [], platform='win32')
PROJECT = {'id': 'pj_1', 'name': 'Demo'}


def item(**kw):
    base = {'id': 'ki_x', 'type': 'FACT', 'state': 'CONFIRMED', 'title': 'T', 'text': '',
            'origin': 'inferred', 'observed_at': None, 'supersedes_id': None,
            'source_kind': None, 'source_ref': None, 'anchors': [], 'purged': False}
    return dict(base, **kw)


def test_an_unknown_knowledge_type_aborts_the_render():
    with pytest.raises(ValueError):
        M.render(PROJECT, [item(id='ki_z', type='MEMO')], HOMES)


def test_empty_text_and_falsy_meta_add_no_line():
    out = M.render(PROJECT, [item(id='ki_e', title='Bare')], HOMES)
    assert out == ('# Memory of Demo\n\nProject `pj_1`. Confirmed knowledge only: 1 items.\n\n'
                   '## FACT\n\n### Bare\n\n- id: ki_e\n- origin: inferred\n')


def test_a_non_text_anchor_is_a_type_error():
    with pytest.raises(TypeError):
        M.render(PROJECT, [item(id='ki_a', anchors=[5])], HOMES)


def test_a_failed_write_leaves_the_target_as_it_was(tmp_path, monkeypatch):
    target = tmp_path / 'memory.md'
    target.write_text('old\n', encoding='utf-8')

    def refuse(src, dst):
        raise PermissionError('held open')
    monkeypatch.setattr(M.os, 'replace', refuse)
    with pytest.raises(OSError):
        M._write(str(target), 'new\n')
    assert target.read_text(encoding='utf-8') == 'old\n'
    assert list(tmp_path.glob('memory.md.*.tmp')) == []


def test_an_unknown_project_exits_two_writes_nothing_and_closes_the_connection(
        archeus_home, tmp_path, monkeypatch):
    Database.open().close()
    opened = []
    real_inspect = connection.inspect

    def inspect(path):
        conn = real_inspect(path)
        opened.append(conn)
        return conn

    monkeypatch.setattr(connection, 'inspect', inspect)
    out = tmp_path / 'memory.md'
    assert cli.main(['memory', 'export', '--project', 'pj_missing', '--out', str(out)]) == 2
    assert not out.exists()
    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute('SELECT 1')
