"""Pins what a spoken object-name has to survive (seam V2-A2, queue 439-5).

An utterance names its object the way a typed line does, and the only place a
*name* becomes a match is `key` (grammar.py:52-53), used on both sides by
`_mission` (:89), `_project` (:101) and `resource` (:108). It folds case and
whitespace and nothing else -- no punctuation, no quote, no hyphen, no NFKC.
That is an input contract on a microphone: a transcript that tidies `R'n'B`
into `RnB`, or drops the `!` the speaker did not say, cannot name that mission
by words and must name it by id instead.

Every assertion is derived from `archeus/core/application/grammar.py` alone --
the convention `tests/v1/unit/test_v2_seams_pin.py` uses for its code rows --
because `docs/` is not in this snapshot and `resolve` reads rows. So
`_mission`, `_project`, `resource` and `resolve` are never called here: no
`Database.open()`, no `migrate`, no monkeypatch of a pinned function, no
thread, no sleep, no filesystem, no network. An unequal `key` pair is already
"no match" at grammar.py:89, which is why no database is needed to pin a
matching rule.

Queue 439-3's `test_v2_seams_grammar_voice_pin.py` owns the verb table and the
conn-free `Control` arms; neither is re-pinned here.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from archeus.core.application import grammar  # noqa: E402


def test_key_folds_case_and_whitespace_and_nothing_else():
    """V2-A2: `key` is casefold plus whitespace, and no more (grammar.py:52-53)."""
    assert grammar.key('  Ship   IT  ') == 'ship it'
    assert grammar.key('Ship It') == grammar.key('SHIP it')
    # casefold *expands* the ligature; `.lower()` would leave '\ufb01le' unequal
    assert grammar.key('\ufb01le') == grammar.key('FILE') == 'file'
    assert grammar.key('\u00fcnicode t\u00eftle') == grammar.key('\u00dcNICODE T\u00eftle ')

    # the half that matters for a microphone: each pair stays unequal, so a
    # transcript that lost the punctuation cannot name the object by words
    assert grammar.key('Ship it!') != grammar.key('Ship it')
    assert grammar.key('R\u2019n\u2019B') != grammar.key("R'n'B")
    assert grammar.key('a b') != grammar.key('a-b')


def test_the_arg_that_is_matched_is_not_the_arg_that_is_remembered():
    """V2-A2: `parse` strips sentence punctuation, `_raw_arg` keeps it (grammar.py:66 vs :73-76).

    `resolve` tries the raw form first (grammar.py:156), which is the only
    reason a mission titled `Ship it!` is reachable by words at all.
    """
    # `_raw_arg` is a private name pinned on purpose: it is the input half of
    # the rule at grammar.py:156, and `resolve` cannot stand in for it because
    # `_mission` reads rows
    assert grammar.parse('pause Ship it').arg == grammar._raw_arg('pause Ship it') == 'Ship it'
    assert grammar.parse('pause Ship it!').arg == 'Ship it'
    assert grammar._raw_arg('pause Ship it!') == 'Ship it!'
    # and case survives the parse, so `key` does the folding once, on both sides
    assert grammar.parse('PAUSE Mission_X').arg == 'Mission_X'


def test_both_readers_are_total_over_hostile_text():
    """V2-A2: ASR hands back None when it hears nothing; neither reader may raise (grammar.py:58, :75)."""
    for text in (None, '', '   ', '\n\t', '\ud800', '!!!', '\U0001F600', 'stop' * 4000):
        assert isinstance(grammar._raw_arg(text), str), repr(text)
        got = grammar.parse(text)
        assert got is None or isinstance(got, grammar.Parsed), repr((text, got))


def test_an_empty_memory_is_never_written():
    """V2-A2: a `remember` whose whole content is the connective is the brain's (grammar.py:67-69)."""
    assert grammar.parse('remember') is None
    assert grammar.parse('remember that') is None
    assert grammar.parse('remember the deploy key rotates').arg == 'the deploy key rotates'
    # the `^that\b` strip is re.I, so a shouted connective is still a connective
    assert grammar.parse('remember THAT the key rotates').arg == 'the key rotates'


def test_dont_use_is_the_one_verb_that_is_not_one_word_and_is_tried_first():
    """V2-A2: `_DONT` is matched before `_WORDS` (grammar.py:59-63), the three spellings of `don't`."""
    assert grammar.parse("don't use codex").verb == 'dont_use'
    assert grammar.parse('do not use codex').verb == 'dont_use'
    assert grammar.parse('don\u2019t use codex').verb == 'dont_use'
    assert grammar.parse("don't use codex").arg == 'codex'
    assert grammar.parse('use codex').verb == 'use'
    # a directive that names no resource is the brain's, not a directive for nothing
    assert grammar.parse("don't use") is None
