"""T-2126: the id, word and action edges of archeus/core/domain that the existing
probes leave open (test_gaps_core_domain_{ids,words,actions}.py, T-741/T-745/T-747,
test_gaps27_core_domain_small_b.py for NUL/padding, test_state_tables.py and
test_gaps_core_domain_states.py for the state tables, which are not re-opened here).

Probes, each with file:line and its status:

ids.py
- ids.py:62 encode: a bool passes the range check as an int and mints a ULID at
  ms 1 (xfail, defect; reachable only through the at_ms/entropy test seam, no
  production caller).
- ids.py:135 kind_of: str() on any object, so an object whose __str__ is an id
  is named a kind while is_id refuses it (xfail, defect; in-process only, the
  wire hands kind_of strings).
- ids.py:is_ulid and is_id: fullwidth digits, Cyrillic lookalikes in the body
  and a Cyrillic prefix letter are refused (pass).
- ids.py:is_id: an object whose str() is a valid id is refused (pass).
- ids.py:60-66 encode/new_ulid: a float millisecond raises TypeError, never a
  silent id (pass).

words.py
- No word carries a format (Cf), private-use, unassigned, no-break space or
  zero-width character, and every word is NFKC-stable (pass).
- No two state keys of one machine fold together under casefold(), so a
  Turkish-dotted or sharp-s spelling cannot shadow a state (pass).

actions.py
- actions.py:72 Action: a bare str argv or paths is iterated character by
  character (xfail, defect; reachable through a stored-dict Action(**kw) at
  authorization.py:522/742/903/1123).
- actions.py:72 Action: a None or bytes argv member becomes the literal argument
  'None' or "b'-rf'" (xfail, defect). Int and bool members are still coerced by
  design and are pinned in test_gaps_core_domain_actions.py.
- Pinned, reporting only (no xfail, owner decision): actions.py:65 accepts a
  target with NUL or newline (openable() refuses them upstream in
  canonical.py:431 workspace_path); actions.py:72 accepts an argv whose first
  member starts with '-' (no domain rule, the harness owns argv); action_hash
  (actions.py:104) does not type-check binding values, so mission_id=5 hashes.

states.py: no new gap found beyond T-325 and test_state_tables.py.
"""

import unicodedata

import pytest

from archeus.core.domain import actions, ids, words

ULID = '01J' + 'A' * 23


class _IdShaped:
    """An object whose str() is a valid mission id: the case kind_of must refuse."""

    def __str__(self):
        return 'msn_' + ULID


def _action(**kw):
    return actions.Action(action_class='exec', target='git', **kw)


# ── ids ──────────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='archeus/core/domain/ids.py:62 — encode accepts a bool '
                   'as the millisecond (True passes 0 <= ms), so a ULID at ms 1 is minted')
def test_encode_refuses_a_bool_as_the_millisecond():
    with pytest.raises((TypeError, ValueError)):
        ids.encode(True, 0)


@pytest.mark.xfail(strict=True, reason='archeus/core/domain/ids.py:135 — kind_of applies str() to '
                   'any object, so an object whose __str__ is a mission id is named a kind '
                   'that is_id refuses')
def test_kind_of_refuses_an_object_that_only_stringifies_to_an_id():
    assert ids.kind_of(_IdShaped()) is None


def test_is_id_refuses_an_object_that_only_stringifies_to_an_id():
    assert ids.is_id(_IdShaped(), 'mission') is False


@pytest.mark.parametrize('value', [
    '０' + ULID[1:],          # fullwidth zero in the time head
    ULID[:-1] + 'А',         # Cyrillic A in the random tail
    ULID[:-1] + 'Е',         # Cyrillic E in the random tail
])
def test_is_ulid_refuses_unicode_lookalikes(value):
    assert ids.is_ulid(value) is False


def test_is_id_refuses_a_cyrillic_prefix_letter_that_looks_like_the_ascii_one():
    assert ids.is_id('уsr_' + ULID, 'user') is False        # Cyrillic u-breve


@pytest.mark.parametrize('fn', [
    lambda: ids.encode(1.0, 0),
    lambda: ids.new_ulid(at_ms=1.0, entropy=0),
])
def test_a_float_millisecond_raises_and_never_mints_an_id(fn):
    with pytest.raises(TypeError):
        fn()


# ── words ────────────────────────────────────────────────────────────────────

_MACHINES = sorted(words.LABELS)
_FORBIDDEN = {' ', '​', '‌', '‍', '⁠', '﻿'}


@pytest.mark.parametrize('machine', _MACHINES)
def test_no_word_carries_a_format_private_unassigned_or_zero_width_character(machine):
    for state, word in words.LABELS[machine].items():
        for ch in word:
            assert unicodedata.category(ch) not in ('Cf', 'Co', 'Cn'), \
                '%s.%s: %r in %r' % (machine, state, ch, word)
            assert ch not in _FORBIDDEN, '%s.%s: %r in %r' % (machine, state, ch, word)


@pytest.mark.parametrize('machine', _MACHINES)
def test_every_word_is_unchanged_by_nfkc(machine):
    for state, word in words.LABELS[machine].items():
        assert unicodedata.normalize('NFKC', word) == word, '%s.%s' % (machine, state)


@pytest.mark.parametrize('machine', _MACHINES)
def test_no_two_state_keys_of_one_machine_fold_together(machine):
    seen = {}
    for state in words.LABELS[machine]:
        folded = state.casefold()
        assert folded not in seen, '%s: %r and %r fold alike' % (machine, seen.get(folded), state)
        seen[folded] = state


# ── actions ──────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='archeus/core/domain/actions.py:72 — a bare str argv is '
                   'iterated per character into a tuple, never refused')
def test_a_bare_string_argv_is_refused_not_split_into_characters():
    with pytest.raises((TypeError, ValueError)):
        _action(argv='git status')


@pytest.mark.xfail(strict=True, reason='archeus/core/domain/actions.py:72 — a bare str paths is '
                   'iterated per character into a tuple, never refused')
def test_a_bare_string_paths_is_refused_not_split_into_characters():
    with pytest.raises((TypeError, ValueError)):
        actions.Action(action_class='read', target='t', paths='src/a.py')


@pytest.mark.xfail(strict=True, reason='archeus/core/domain/actions.py:72 — a None or bytes argv '
                   'member is str()ed into the literal argument (\'None\' or "b\'...\'"), a '
                   'silent value no caller wrote')
@pytest.mark.parametrize('member', [None, b'--output=x'])
def test_a_none_or_bytes_argv_member_is_refused_not_stringified(member):
    with pytest.raises((TypeError, ValueError)):
        _action(argv=['git', member])


def test_a_str_argv_member_still_canonicalises_to_its_text():
    assert _action(argv=['git', 'status']).argv == ('git', 'status')
