"""Pins the control-verb decisions a voice loop can make with NO database at all (V2-A2).

A spoken utterance is *read* by the grammar and never obeyed directly: `parse` has
to be total over ASR garbage, and the arms of `resolve` that answer from the text
alone (`approve`, `reject`, `remember`, `estop`, `*_all`, bare `status`, bare `why`
in a mission thread) have to answer before any row is read — that is V2-A2's
latency argument. Each probe pins one of those properties exactly as
`archeus/core/application/grammar.py` has it in this snapshot, quoting the code and
nothing else, in the convention `tests/v1/unit/test_v2_seams_pin.py` uses for its
code rows. A change to those arms turns the matching probe red.

The arms that must read rows (`pause`/`resume`/`cancel`/`stop` with an object,
`reprioritise`, `use`/`dont_use`, `status <project>`) are deliberately NOT pinned
here: they are covered against a live connection in `tests/v1/integration/`
(`test_p195_core.py`, `test_chat_verbs.py`, `test_directives.py`), and duplicating
those rows here would pin a database the seam is meant to avoid.

No `Database.open()`, no `TempCore`, no migrate, no monkeypatch of the pinned
functions, no thread, no sleep, no filesystem, no network: `resolve` is never
called with a real connection, only with `NoDB()` or `None`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from archeus.core.application import grammar          # noqa: E402
from archeus.core.domain import ids                   # noqa: E402


class NoDB:
    """A stand-in for a connection that is never opened.

    Any attribute read on it (which is what `rows.where`/`rows.get` would do first)
    raises, so an arm that starts reading rows fails with a message naming the arm
    instead of a `TypeError` from `None`.
    """

    def __getattr__(self, name):
        raise AssertionError('resolve read the database (attribute %r)' % name)


#: Text an ASR pass may hand to `parse`: None, blanks, control characters, an
#: unpaired surrogate, a non-ASCII emoji, punctuation-only, a trailing-space verb,
#: a 4000-word repetition and a punctuated verb (probe 1).
HOSTILE = (None, '', '   ', '\n\t', '\ud800', '\x00', '\U0001F600', '.', '!!!',
           'pause ', 'why', 'remember', 'stop' * 4000, 'Pause!.')


def test_probe1_parse_is_total_over_hostile_text():
    """V2-A2: parse never raises on ASR text; it returns None or a Parsed of two strings (grammar.py:56-70)."""
    for text in HOSTILE:
        got = grammar.parse(text)
        assert got is None or isinstance(got, grammar.Parsed), (repr(text), got)
        if got is not None:
            assert isinstance(got.verb, str) and isinstance(got.arg, str), (repr(text), got)


def test_probe2_a_verb_is_a_verb_only_as_the_first_word():
    """V2-A2: a sentence that merely contains a control word is the brain's, not a control verb (grammar.py:45, 62-70)."""
    assert grammar.parse('pausebird') is None
    assert grammar.parse('please pause mission_x') is None
    assert grammar.parse('stopping work') is None
    assert grammar.parse('pause mission_x').arg == 'mission_x'
    assert grammar.parse('Stop mission_x.').verb == 'stop'
    assert grammar.parse('PAUSE mission_x').verb == 'pause'
    assert grammar.parse('pause Ship it').verb == 'pause'


def test_probe3_spellings_collapse_to_one_verb_and_the_namedtuples_are_fixed():
    """V2-A2: VERBS is the one spelling table, and Parsed/Control keep their fields (grammar.py:30-43)."""
    assert grammar.parse('reprioritize m 2').verb == 'reprioritise'
    assert grammar.parse('reprioritise m 2').verb == 'reprioritise'
    assert grammar.parse('reprioritize m 2').verb == grammar.parse('reprioritise m 2').verb
    #: the estop arm (grammar.py:143-145) demands the arg be exactly 'stop'
    assert grammar.parse('emergency stop') == grammar.Parsed('estop', 'stop')
    assert grammar.parse("don't use codex").verb == 'dont_use'
    assert grammar.parse('do not use codex').verb == 'dont_use'
    assert grammar.parse("don't use codex").verb == grammar.parse('do not use codex').verb
    assert grammar.Parsed._fields == ('verb', 'arg')
    assert len(grammar.Control._fields) == 3
    assert grammar.Control._fields[0] == 'verb'


def test_probe4_the_conn_free_arms_answer_without_touching_a_connection():
    """V2-A2: approve/reject/remember/estop/*_all/bare status/bare why answer from the text alone (grammar.py:128-147, 167-175)."""
    mission = ids.new_id('mission')
    #: (text, kwargs, the Control the source arms return, or None for the brain's)
    cases = [
        ('approve', {}, grammar.Control('approve', None, '')),
        ('reject anything', {}, grammar.Control('reject', None, 'anything')),
        ('remember that the deploy key rotates quarterly', {},
         grammar.Control('remember', None, 'the deploy key rotates quarterly')),
        ('emergency stop', {}, grammar.Control('estop', None, '')),
        ('emergency halt', {}, None),
        ('pause all', {}, grammar.Control('pause_all', None, '')),
        ('resume ALL.', {}, grammar.Control('resume_all', None, '')),
        ('status', {}, grammar.Control('status', None, '')),
        ('why', {'mission': mission}, grammar.Control('why', {'kind': 'mission', 'id': mission}, '')),
        ('why', {}, None),
    ]
    for text, kwargs, want in cases:
        for conn in (NoDB(), None):
            got = grammar.resolve(conn, text, **kwargs)
            assert got == want, (text, type(conn).__name__, got, want)
            if got is not None:
                assert got.target is None or set(got.target) == {'kind', 'id'}, (text, got)
    #: the three text-only verbs pass parse's arg through unchanged (grammar.py:128-131)
    for text in ('approve', 'reject anything', 'remember that the deploy key rotates quarterly'):
        expected = grammar.parse(text).arg
        assert grammar.resolve(NoDB(), text).arg == expected, text
        assert grammar.resolve(None, text).arg == expected, text


def test_probe5_the_row_stop_is_dispatched_outside_the_mission_verb_tuple():
    """V2-A2: the stop_running-or-cancel choice lives at grammar.py:155-165, so 'stop' may not join MISSION_VERBS."""
    assert 'stop' not in grammar.MISSION_VERBS
    assert grammar.MISSION_VERBS == ('pause', 'resume', 'cancel')
    assert grammar.ALL_VERBS == {'pause': 'pause_all', 'resume': 'resume_all'}
    assert set(grammar.ALL_VERBS) <= set(grammar.MISSION_VERBS)
