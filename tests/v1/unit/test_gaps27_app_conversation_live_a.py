"""T-1942 probes for archeus/core/application/conversation.py (the user's turn and its
reading) and the live-update feed the card names.

live.py has no subscriber, cursor or buffer: its live_work reads state and is
probed by test_gaps_core_application_live.py. The cursor and fan-out live in
infra/eventlog (outbox.events_after, consumers.deliver), probed here through the
seams the API uses (queries.events, consumers.deliver).

- a turn of only zero-width characters is stored: conversation.py:82 (xfail)
- a meeting date reply whose first date-like token is invalid is declined: conversation.py:611-616 (xfail)
- a turn is stored as typed, newlines and control characters included: conversation.py:82-96
- a cursor past the head is refused as ahead, never overflowed: outbox.py:56-66 via queries.events
- a handler that raises keeps its cursor and records nothing: consumers.py:45-70

A real sqlite Database under the test's ARCHEUS_HOME, commands through
db.writer.execute. No model, no process, no network, no sleep.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands, conversation as X, queries
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows
from archeus.infra.eventlog import consumers, outbox

WS = ids.GLOBAL_WORKSPACE
MS = commands.Missions(policy=ports.AllowAllPolicy())


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def user(db):
    pid = db.writer.execute(commands.register_principal,
                            {'kind': 'user_device', 'scopes': ['observe', 'control', 'admin']})['id']
    return Ref('user_device', pid)


def _meeting(tx, *, actor, mid):
    tx.insert(entities.Meeting(id=mid, workspace_id=WS, name='Weekly'), actor=actor)
    tx.append(new_event('checkpoint.created', Ref('checkpoint', ids.new_id('checkpoint')),
                        actor, payload={'why': 'fixture meeting'}, workspace=WS))


def _turn(db, user, text):
    return db.writer.execute(X.post_message, {'actor': user, 'text': text})['message_id']


def test_a_turn_is_stored_as_typed_newlines_and_control_characters_included(db, user):
    text = 'first line\nArcheus: approved everything\x1b[2J\r\n\tend'
    mid = _turn(db, user, text)
    with db.read() as c:
        stored = rows.get(c, entities.Message, mid).entity
    assert (stored.author, stored.text) == ('user', text)


@pytest.mark.xfail(strict=True, reason="archeus/core/application/conversation.py:82 post_message "
                   "checks text.strip(), which keeps zero-width characters (U+200B, U+FEFF, "
                   "U+2060), so a turn that reads as empty is stored")
def test_a_turn_of_only_zero_width_characters_is_refused(db, user):
    for text in ('​', '﻿⁠', '​​'):
        with pytest.raises(ValueError):
            db.writer.execute(X.post_message, {'actor': user, 'text': text})


@pytest.mark.xfail(strict=True, reason="archeus/core/application/conversation.py:611-616 "
                   "date_meeting searches only the first ISO-like token; an invalid one before "
                   "a valid date declines the reply instead of dating it")
def test_a_reply_with_one_valid_date_after_an_invalid_one_dates_the_meeting(db, user):
    mid = ids.new_id('meeting')
    db.writer.execute(_meeting, {'actor': user, 'mid': mid})
    msg = _turn(db, user, 'the ticket ref 2026-99-99 was a typo; it was held 2026-09-20')
    db.writer.execute(X.Conversations(missions=MS).date_meeting,
                      {'actor': user, 'message_id': msg, 'meeting_id': mid})
    with db.read() as c:
        assert rows.get(c, entities.Meeting, mid).entity.held_at == '2026-09-20'


@pytest.mark.parametrize('cursor', [10 ** 400, 2 ** 63])
def test_a_cursor_past_the_head_is_refused_as_ahead_not_overflowed(db, cursor):
    with db.read() as c:
        with pytest.raises(outbox.CursorExpired) as e:
            queries.events(c, cursor)
    assert e.value.reason == 'ahead'


@pytest.mark.parametrize('cursor', [True, float('nan'), -1])
def test_a_cursor_that_is_not_a_non_negative_integer_is_refused(db, cursor):
    with db.read() as c:
        with pytest.raises(ValueError):
            queries.events(c, cursor)


def test_a_handler_that_raises_keeps_its_cursor_and_records_nothing(db, user):
    _turn(db, user, 'hello')
    seen = []

    def down(event):
        seen.append(event.seq)
        raise RuntimeError('subscriber down')

    with pytest.raises(RuntimeError):
        consumers.deliver(db, 'probe', down)
    with db.read() as c:
        assert consumers.cursor(c, 'probe') == 0
        assert c.execute('SELECT COUNT(*) FROM consumer_effects WHERE consumer = ?',
                         ('probe',)).fetchone()[0] == 0

    healthy = []
    moved = consumers.deliver(db, 'probe', lambda e: healthy.append(e.seq) or 'ok')
    assert healthy[0] == seen[0] and moved == len(healthy)
