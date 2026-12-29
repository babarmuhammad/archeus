"""fyq1611 (Qwen T-2782 F2, F3, F7; owner Q326, Q327): invisible characters in the chat
grammar. `stop` tolerates a format (Cf) character, so `emergency st<ZWSP>op` still asks
the estop card; `all` stays strict, so `pause al<ZWSP>l` is the brain's, never the
mission titled `all`; a new mission whose title folds to a live one's gets a warning
and is still created. Characters are written as \\u escapes on purpose."""
import logging

import pytest

from archeus.core.application import commands, grammar
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

ACTOR = Ref('user_device', ids.new_id('principal'))
ZWSP = '​'
SOFT_HYPHEN = '­'
BOM = '﻿'


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _mission(db, title):
    def run(conn, **_):
        return commands.create_mission(conn, actor=ACTOR, title=title, objective='o')
    return db.writer.execute(run, {})['id']


def _resolve(db, text):
    with db.read() as conn:
        return grammar.resolve(conn, text)


def _state(db, mid):
    with db.read() as conn:
        return rows.get(conn, entities.Mission, mid).entity.state


@pytest.mark.parametrize('text', [
    'emergency st' + ZWSP + 'op',
    'emergency st' + SOFT_HYPHEN + 'op',
    'emergency st' + BOM + 'op',
])
def test_an_invisible_character_in_stop_still_asks_the_estop_card(db, text):
    assert _resolve(db, text) == grammar.Control('estop', None, '')


def test_the_plain_estop_is_unchanged_and_a_longer_word_is_not_stop(db):
    assert _resolve(db, 'emergency stop') == grammar.Control('estop', None, '')
    assert _resolve(db, 'emergency stopp') is None
    assert _resolve(db, 'emergency sto' + ZWSP + 'pp') is None


@pytest.mark.parametrize('text', ['pause al' + ZWSP + 'l', 'resume al' + SOFT_HYPHEN + 'l'])
def test_a_near_miss_bulk_word_never_pauses_a_mission_titled_all(db, text):
    mid = _mission(db, 'all')
    assert _resolve(db, text) is None
    assert _state(db, mid) == 'CREATED'


def test_the_plain_bulk_word_still_means_all_and_the_id_still_names_the_mission(db):
    mid = _mission(db, 'all')
    assert _resolve(db, 'pause all') == grammar.Control('pause_all', None, '')
    assert _resolve(db, 'pause ' + mid) == grammar.Control(
        'pause', {'kind': 'mission', 'id': mid}, mid)


def test_a_colliding_mission_title_warns_and_is_still_created(db, caplog):
    first = _mission(db, 'Plan')
    caplog.set_level(logging.WARNING, logger='archeus.core')
    mid = _mission(db, 'pl' + SOFT_HYPHEN + 'an')
    warned = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warned) == 1
    assert first in warned[0].getMessage() and mid in warned[0].getMessage()
    assert _state(db, mid) == 'CREATED'


def test_a_distinct_mission_title_does_not_warn(db, caplog):
    _mission(db, 'Plan')
    caplog.set_level(logging.WARNING, logger='archeus.core')
    _mission(db, 'Plan B')
    assert [r for r in caplog.records if r.levelno == logging.WARNING] == []


def test_a_title_that_keeps_colliding_is_warned_about_once(db, caplog):
    """One line per live twin made every creation slower than the last (CI: 20 a second)."""
    caplog.set_level(logging.WARNING, logger='archeus.core')
    for _ in range(4):
        _mission(db, 'Plan')
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_an_unreadable_mission_does_not_stop_a_new_one(db):
    broken = _mission(db, 'Plan')
    db.writer.execute(lambda tx: tx.conn.execute(
        "UPDATE missions SET body = '{' WHERE id = ?", (broken,)) and None, {})
    assert _state(db, _mission(db, 'Other')) == 'CREATED'
