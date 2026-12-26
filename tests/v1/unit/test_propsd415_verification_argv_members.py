"""T-3285: a `checks[].argv` member is type-checked, or how a float argv is stored and replayed.

The slice this card owns is `archeus/core/domain/entities.py:1393-1400` — the
`for c in self.checks:` loop inside `Verification._check`. Selected branch: the
arm that runs *after* the name/kind/result guard (1394-1397) and *before* the
`output_sha256` guard (1398-1400), which until this card did not exist at all:
the loop validated `name` (str), `kind` (in `CHECK_KINDS`), `result` (in
`CHECK_RESULTS`) and `output_sha256` (hex64) and said nothing about the
documented `argv?` member (the field comment at entities.py:1371 lists `argv?`),
so `{'name': 'run', 'kind': 'command', 'result': 'pass', 'argv': ['python', 3.14]}`
was accepted and stored verbatim. Owner Q107 mandates refusing a float argv
member, and the guard goes in the loop itself — the one shared place — so every
caller (writer, replay, JSON load) gets it, not one caller only.

Seam: pure entity construction through `Verification(...)` with synthetic ids
only, built the way `tests/v1/unit/test_gaps_core_domain_entities_b.py:53-59`
builds one (`_verification`, `id=ids.new_id('verification')`,
`subject=Ref('task', ids.new_id('task'))`, `verifier='code'`), so only the check
dict varies. No DB, no rows, no clock, no process: `argv` here is a stored
command *record*, data only, never spawned.

RED-then-promoted, stated as a fact and not as a claim. The card routed probes 1
and 2 as `@pytest.mark.xfail(strict=True, reason="entities.py:1393-1400: a
non-string argv member (a float) passes Verification._check; Q107 not
implemented")` and that red was seen first, in this tree before the guard:
`3 passed, 4 xfailed`. The card also names the guard itself in its scope and
lands it in this card, so with the marker still on the four probes then read
`4 failed, 3 passed`, each failure the `[XPASS(strict)]` of a fixed arm. They
are therefore delivered already promoted (the review step's "promote") — a
strict xfail on a fixed arm is a red file, and if the guard were ever reverted
the probes would go quietly green as `xfailed`, the opposite of RULES 11. The
card's marker is kept verbatim in each probe docstring, at the marker's place;
removing the shipped guard fails probes 1 and 2 for real.

Probes 3-5 are the anti-over-refuse pins the card asks for as plain green: a
list of strings, a tuple of strings and no `argv` at all all build cleanly,
before and after the guard. Closest existing assertions, not copied:
`tests/v1/unit/test_gaps_core_domain_entities_b.py:548-593` pins name/kind/
result/sha256 and never touches argv; `tests/v1/unit/test_gaps27_core_entities_round2_b.py:181`
carries `argv: ['a']`, a valid string, so it never probes a non-string member.
"""

import pytest

from archeus.core.domain import entities as E, ids
from archeus.core.domain.values import Ref

#: a check the shipped guards already accept; only `argv` varies below
RUN = {'name': 'run', 'kind': 'command', 'result': 'pass'}
STATE = {'name': 'state', 'kind': 'state', 'result': 'pass'}


def _verification(**kw):
    """tests/v1/unit/test_gaps_core_domain_entities_b.py:53-59, copied into this one file."""
    kw.setdefault('subject', Ref('task', ids.new_id('task')))
    kw.setdefault('verifier', 'code')
    return E.Verification(id=ids.new_id('verification'), **kw)


# ── probes 1-2: the defect, pinned red and promoted with the guard ──────────

def test_a_float_argv_member_is_refused():
    """entities.py:1393-1400, card marker kept at its place:
    `@pytest.mark.xfail(strict=True, reason="entities.py:1393-1400: a non-string
    argv member (a float) passes Verification._check; Q107 not implemented")`.
    Red as delivered (the run was an `xfailed`); promoted with the guard the card
    lands in this same slice, so the defect may not come back quietly.
    """
    with pytest.raises(ValueError, match='argv'):
        _verification(checks=(dict(RUN, argv=['python', 3.14]),))


@pytest.mark.parametrize('argv', [
    ['python', None],
    [123],
    'python',
], ids=['none-member', 'int-member', 'bare-string'])
def test_a_lone_non_string_argv_member_is_refused(argv):
    """entities.py:1393-1400, same card marker as probe 1:
    `@pytest.mark.xfail(strict=True, reason="entities.py:1393-1400: a non-string
    argv member (a float) passes Verification._check; Q107 not implemented")`.
    A `None`, an `int` and a bare string (a string is iterable, but it is not a
    list of strings) are each refused, and never stored as a replayable command.
    """
    with pytest.raises(ValueError, match='argv'):
        _verification(checks=(dict(RUN, argv=argv),))


# ── probes 3-5: the guard must not over-refuse ─────────────────────────────

def test_a_list_of_argv_strings_is_stored_verbatim():
    """entities.py:1393-1400: the accepted side of the guard; a list becomes the
    tuple `__post_init__` coerces, and every member is kept as written."""
    check = dict(RUN, argv=['python', '-m', 'pytest'])
    assert _verification(checks=(check,)).checks == (check,)


def test_a_tuple_of_argv_strings_is_stored_verbatim():
    """entities.py:1393-1400: a tuple of strings is as much a list of strings as
    a list is, and the recorded command is not rewritten by the guard."""
    check = dict(RUN, argv=('python', 'test.py'))
    assert _verification(checks=(check,)).checks == (check,)


def test_a_check_with_no_argv_at_all_still_builds():
    """entities.py:1393-1400: `argv?` is optional (entities.py:1371); a check that
    names no command must not be refused by a guard added for argv."""
    assert _verification(checks=(STATE,)).checks == (STATE,)
