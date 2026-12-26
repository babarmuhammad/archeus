"""Qwen T-2764 F1: `key()` drops format characters so a pasted title matches its plain
twin, but the bulk keyword `all` must match only as typed: a zero-width space inside
`all` must not turn `pause a<ZWSP>ll` into pause_all, which acts at once. `stop` (the
estop word, which only asks for a card) tolerates format characters (fyq1611 Q326)."""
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


def test_a_format_character_inside_stop_still_asks_the_emergency_stop_card(db):
    # fyq1611 (Q326, F2): `stop` tolerates format characters; `all` stays strict above
    assert _resolve(db, 'emergency s​top') == grammar.Control('estop', None, '')


def test_the_plain_keywords_still_work(db):
    assert _resolve(db, 'pause ALL') == grammar.Control('pause_all', None, '')
    assert _resolve(db, 'emergency stop') == grammar.Control('estop', None, '')
