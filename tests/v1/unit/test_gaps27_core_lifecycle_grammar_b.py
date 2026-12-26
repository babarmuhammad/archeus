"""T-2163: probes of archeus/core/application/lifecycle.py and grammar.py for defects a
real caller (chat text, an HTTP body) can reach, plus pins for untested behaviour
that is correct. Read against the existing gap tests, so nothing here repeats
their pins. Confirmed defects are strict xfails with the file:line in the reason.

Tests (this file's line; the defect or pin's source line is in its reason or docstring):
- test_gaps27_core_lifecycle_grammar_b.py test_a_mission_titled_with_a_trailing_bang_is_referable_by_title: fixed (grammar.py _raw_arg), was xfail on grammar.py:63 and :80
- test_gaps27_core_lifecycle_grammar_b.py test_a_bare_control_verb_with_sentence_punctuation_is_the_verb: fixed (grammar.py _WORDS), was xfail on grammar.py:59
- test_gaps27_core_lifecycle_grammar_b.py test_approve_and_reject_keep_their_words_for_the_card: pin, grammar.py:119-120
- test_gaps27_core_lifecycle_grammar_b.py test_a_reason_of_only_zero_width_characters_is_refused: xfail (owner decision pending), lifecycle.py:102
- test_gaps27_core_lifecycle_grammar_b.py test_a_non_integer_expected_version_is_refused_and_writes_nothing: pin, lifecycle.py:106-108
- test_gaps27_core_lifecycle_grammar_b.py test_a_reprioritise_beyond_the_integer_range_is_declined_not_crashed: fixed (commands.py range check, conversation.py catches ValueError)

Helpers follow tests/v1/unit/test_gaps_core_application_grammar.py and
tests/v1/unit/test_gaps_core_application_lifecycle.py: the real database on the
test's own home, rows written with the writer, no process, no network.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands, grammar, lifecycle
from archeus.core.application.conversation import Conversations
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

ACTOR = Ref('user_device', ids.new_id('principal'))
Z = '2026-01-01T00:00:00.000Z'


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _write(db, *new):
    def run(tx, **_):
        for e in new:
            tx.insert(e, actor=ACTOR)
        tx.append(new_event('mission.updated', Ref('mission', new[0].id), ACTOR,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})


def _mission(title, state='CREATED', mid=None):
    return entities.Mission(id=mid or ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                            title=title, objective='o', state=state)


def _resolve(db, text, **kw):
    with db.read() as conn:
        return grammar.resolve(conn, text, **kw)


# ── grammar: a reference is the exact title, and a verb is a verb ───────────

def test_a_mission_titled_with_a_trailing_bang_is_referable_by_title(db):
    m = _mission('Ship it!')
    _write(db, m)
    got = _resolve(db, 'pause Ship it!')
    assert got is not None and got.target == {'kind': 'mission', 'id': m.id}


def test_a_bare_control_verb_with_sentence_punctuation_is_the_verb(db):
    assert grammar.parse('stop!') == grammar.Parsed('stop', '')
    assert grammar.parse('pause.') == grammar.Parsed('pause', '')


@pytest.mark.parametrize('text, verb, arg', [('approve Ship it', 'approve', 'Ship it'),
                                             ('reject', 'reject', '')],
                         ids=['approve-with-words', 'reject-bare'])
def test_approve_and_reject_keep_their_words_for_the_card(db, text, verb, arg):
    """grammar.py:119-120: approve and reject are bound to a card, never to the
    mission their words name, so the words ride as the arg and the target stays None."""
    _write(db, _mission('Ship it'))
    assert _resolve(db, text) == grammar.Control(verb, None, arg)


# ── lifecycle: a reason is the audit trail, a version is a number ───────────

@pytest.mark.xfail(strict=True, reason=(
    'owner decision pending: lifecycle.py:102 reason.strip() counts zero-width characters '
    'as text, so a reason of only U+200B/U+2060 passes and an invisible, empty audit reason '
    'is written with the move'))
def test_a_reason_of_only_zero_width_characters_is_refused(db):
    m = _mission('M')
    _write(db, m)
    with pytest.raises(ValueError, match='needs a reason'):
        db.writer.execute(lambda tx: lifecycle.fire(
            tx, entities.Mission, m.id, 'start', actor=ACTOR, reason='​⁠'), {})
    with db.read() as r:
        assert rows.get(r, entities.Mission, m.id).entity.state == 'CREATED'


@pytest.mark.parametrize('arg', ['9223372036854775808', '9' * 4301], ids=['int64', 'digits'])
def test_a_reprioritise_beyond_the_integer_range_is_declined_not_crashed(db, arg):
    m = _mission('M')
    _write(db, m)
    convs = Conversations(missions=commands.Missions(policy=ports.AllowAllPolicy()),
                          harnesses=lambda: ())
    _, resolution = db.writer.execute(
        lambda tx, **_: convs._reprioritise(tx, ACTOR, m.id, arg, None), {})
    assert resolution == 'declined'
    with db.read() as r:
        assert rows.get(r, entities.Mission, m.id).entity.priority == 0


@pytest.mark.parametrize('expected', ['1', 1.0, True], ids=['str', 'float', 'bool'])
def test_a_non_integer_expected_version_is_refused_and_writes_nothing(db, expected):
    """lifecycle.py:106-108: `type(expected_version) is not int` refuses a value that
    is not an int, even one equal to the row's version. A JSON client sending "1" or
    true is refused with ValueError (400, owner decision r51; only a different int is a
    VersionConflict) and the row and its trail are untouched."""
    m = _mission('M')
    _write(db, m)
    with pytest.raises(ValueError, match='expected_version is an integer'):
        db.writer.execute(lambda tx: lifecycle.fire(
            tx, entities.Mission, m.id, 'start', actor=ACTOR, reason='go',
            expected_version=expected), {})
    with db.read() as r:
        row = rows.get(r, entities.Mission, m.id)
    assert (row.entity.state, row.version) == ('CREATED', 1)
