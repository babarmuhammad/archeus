"""fyq1513: the control grammar's `key` drops Unicode format characters, and a
title pair that folds to one key is reported as ambiguous instead of silently
being the brain's.

Triage T-2735 finding 9 (C3): `key` (grammar.py:53) folds case and NFC but
keeps category Cf characters (U+200B zero-width space, U+200D, U+00AD soft
hyphen, U+FEFF BOM), so a dictated or pasted title `café​` misses
the stored `café` and the verb goes to the brain.

Triage T-2735 finding 10 (C3b): two live missions whose titles fold to one
key make `_one` return None, so `resolve` returns None and the text goes to
the brain with no word that a title collided. Owner Q202 option A: report it.
`resolve` keeps returning None (the brain's), so the report is an explicit
helper, `ambiguous_missions`, that the caller can ask for.

Every test drives the real `resolve` path (or the helper) over a real
database in the test's own temporary ARCHEUS_HOME. Nothing else runs.
"""

import pytest

from archeus.core.application import grammar
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

ACTOR = Ref('user_device', ids.new_id('principal'))
ZWSP = '​'
SOFT_HYPHEN = '­'
BOM = '﻿'
CAFE = 'café'


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    d = Database.open()
    yield d
    d.close()


def _write(db, *new):
    def run(tx, **_):
        for e in new:
            tx.insert(e, actor=ACTOR)
            tx.append(new_event('mission.updated', Ref(type(e)._ID, e.id), ACTOR,
                                payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})


def mission(title, state='CREATED'):
    return entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                            title=title, objective='o', state=state)


def resolve(db, text, **kw):
    with db.read() as conn:
        return grammar.resolve(conn, text, **kw)


def ambiguous(db, text):
    with db.read() as conn:
        return grammar.ambiguous_missions(conn, text)


# ── C3: format characters do not change a title's key ───────────────────────

@pytest.mark.parametrize('noisy', [CAFE + ZWSP, CAFE + SOFT_HYPHEN, BOM + CAFE,
                                   'café‍'])
def test_format_characters_are_not_part_of_a_key(noisy):
    """grammar.py:53 — `key` must drop category Cf after casefold and NFC.
    Before the fix the four spellings below keep their format character and
    differ from the plain word."""
    assert grammar.key(noisy) == CAFE


def test_a_key_still_collapses_spaces_around_a_format_character():
    """Dropping Cf must not leave a double space behind: `ship ​ it` is
    the same title as `ship it`."""
    assert grammar.key('ship ​ it') == 'ship it'


def test_a_typed_reference_with_a_format_character_resolves_the_mission(db):
    """grammar.py:157 (mission-verb branch) through grammar.py:90 (`_mission`
    key match): `pause café<U+200B>` obeys the mission titled `café`. Red
    before the fix: the typed key keeps U+200B and matches nothing, so the
    verb is the brain's."""
    m = mission(CAFE)
    _write(db, m)
    assert resolve(db, 'pause ' + CAFE + ZWSP) == grammar.Control(
        'pause', {'kind': 'mission', 'id': m.id}, CAFE + ZWSP)


def test_a_stored_title_with_a_format_character_resolves_from_the_plain_word(db):
    """The mirror: the mission was stored with U+00AD in it (a pasted title),
    the operator types the plain word. Red before the fix."""
    m = mission('Ship' + SOFT_HYPHEN + 'It')
    _write(db, m)
    assert resolve(db, 'stop ShipIt') == grammar.Control(
        'cancel', {'kind': 'mission', 'id': m.id}, 'ShipIt')


# ── C3b: two live titles that fold to one key are reported ──────────────────

def test_two_live_titles_that_fold_to_one_key_are_reported_and_stay_the_brains(db):
    """grammar.py:80-81 `_one` gives None for two matches, so `resolve` is None
    (the brain's, unchanged). `ambiguous_missions` names both missions, so the
    caller can tell the user which two titles collide. Red before the fix:
    the helper does not exist."""
    # a soft hyphen, not ZWSP: Core refuses ZWSP in a title since fyq1539
    a, b = mission('Ship It'), mission('ship' + SOFT_HYPHEN + ' it')
    _write(db, a, b)
    assert resolve(db, 'pause Ship It') is None
    assert sorted(ambiguous(db, 'pause Ship It')) == sorted([a.id, b.id])


def test_a_single_title_is_not_reported_as_ambiguous(db):
    """One live mission named `Ship It`: nothing to report. Green before and
    after, pinned so the helper cannot report every reference."""
    m = mission('Ship It')
    _write(db, m)
    assert ambiguous(db, 'pause Ship It') == []
    assert resolve(db, 'pause Ship It').target == {'kind': 'mission', 'id': m.id}


def test_a_cancelled_title_does_not_make_a_reference_ambiguous(db):
    """Only live missions count, as in `_mission`: a cancelled `Ship It` next
    to a live one is not a collision. Green before and after."""
    live, done = mission('Ship It'), mission('Ship It', state='CANCELLED')
    _write(db, live, done)
    assert ambiguous(db, 'pause Ship It') == []
    assert resolve(db, 'pause Ship It').target == {'kind': 'mission', 'id': live.id}


def test_an_unknown_reference_is_not_ambiguous(db):
    """No match at all is the brain's, not a collision. Green before and after."""
    _write(db, mission('Ship It'))
    assert ambiguous(db, 'pause Something else') == []
    assert ambiguous(db, 'hello there') == []
