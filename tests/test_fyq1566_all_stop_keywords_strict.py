"""Qwen T-2764 F1: `key()` drops format characters so a pasted title matches its plain
twin, but the bulk keywords `all` and `stop` must match only as typed: a zero-width
space inside `all` must not turn `pause a<ZWSP>ll` into pause_all, which acts at once."""
import pytest

from archeus.core.application import grammar
from archeus.infra.db import Database


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    d = Database.open()
    yield d
    d.close()


def _resolve(db, text):
    with db.read() as conn:
        return grammar.resolve(conn, text)


@pytest.mark.parametrize('text', ['pause a​ll', 'resume al­l', 'pause ﻿all'])
def test_a_format_character_inside_all_is_not_the_bulk_verb(db, text):
    assert _resolve(db, text) is None


def test_a_format_character_inside_stop_is_not_the_emergency_stop(db):
    assert _resolve(db, 'emergency s​top') is None


def test_the_plain_keywords_still_work(db):
    assert _resolve(db, 'pause ALL') == grammar.Control('pause_all', None, '')
    assert _resolve(db, 'emergency stop') == grammar.Control('estop', None, '')
