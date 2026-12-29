"""Triage r54 (Qwen T-2284/T-2285/T-2283 rechecked on int32): the gaps left by the r53 fixes."""

import os

import pytest

from archeus.core.verification import evidence


def test_a_workspace_link_out_of_the_workspace_does_not_make_a_program_inside(tmp_path, monkeypatch):
    """`scripts` resolving outside the workspace: the program is refused although its text is
    inside. realpath is faked because this host cannot create symlinks."""
    ws = tmp_path / 'ws'
    ws.mkdir()
    link = os.path.join(str(ws), 'scripts')
    outside = str(tmp_path / 'elsewhere')
    real = os.path.realpath

    def fake(p):
        n = os.path.normpath(p)
        return outside + n[len(link):] if n == link or n.startswith(link + os.sep) else real(p)

    monkeypatch.setattr(os.path, 'realpath', fake)
    assert evidence.argv_of('scripts/run.sh test', str(ws)) is None


def test_a_workdir_that_is_a_link_even_inside_the_cwd_is_refused_by_deliver(tmp_path, monkeypatch):
    from archeus.core.sessions import service
    ns = os.path.join(str(tmp_path), '.archeus')
    real = os.path.islink
    monkeypatch.setattr(os.path, 'islink', lambda p: True if os.path.normpath(p) == ns else real(p))
    with pytest.raises(ValueError, match='link'):
        service._deliver(str(tmp_path), service.delivery_path(str(tmp_path), 's', 'a' * 64), b'x')
    assert not os.path.exists(ns)


def test_a_float_sum_that_overflows_is_dropped_not_raised():
    from archeus.core import calls as OC
    assert OC._add({'tokens_in': 10 ** 400}, {'tokens_in': 1.5}, first=False) == {}


def test_memory_export_of_a_database_that_cannot_be_opened_exits_one(tmp_path, monkeypatch, capsys):
    import sqlite3

    from archeus.core import memory_export
    from archeus.infra.db import connection
    db = tmp_path / 'archeus.db'
    db.write_bytes(b'x')
    monkeypatch.setattr(connection, 'db_path', lambda: str(db))

    def refuse(path):
        raise sqlite3.OperationalError('unable to open database file')

    monkeypatch.setattr(connection, 'inspect', refuse)
    assert memory_export.export('prj_x', str(tmp_path / 'out.md')) == 1
    assert 'not a readable Archeus database' in capsys.readouterr().err
