"""T-2132 (P20): edge probes for instants.py, values.py, levels.py, bm25.py and lexical.py.

Each probe is named by its source line at worktree HEAD 9c4ba5df. Status: `open` is a
strict xfail (a real defect, the assert fails on the named line); `pass` is a plain pin
of a correct edge. No row was FIXED: none of these rows had an xfail before this file.

archeus/core/domain/instants.py
  I1 :18  7- and 9-digit fractional seconds (RFC 3339 nanoseconds) read as no instant -> open
  I2 :46  a naive `now` compared with an aware reset raises TypeError -> open
  I3 :18  an offset other than Z is kept as written and keyed in UTC -> pass
  I4 :33  keys sort in time order across mixed zones -> pass
  I5 :18  a DST-gap wall time with an explicit offset needs no local zone -> pass
  I6 :46  round trip: `at` re-read gives the same written reset -> pass

archeus/core/domain/values.py
  V1 :59  Ref.from_wire refuses non-mapping, non-str key, non-str id -> pass
  V2 :59  Ref is frozen -> pass

archeus/core/context/levels.py
  L1 :47  a bool signal is scored as 1.0 (bool is an int) -> open (latent, see reason)
  L2 :47  a NaN or inf signal propagates into the score -> open (latent)

archeus/infra/search/bm25.py
  B1 :25-27 all-identical documents with no match: all 0.0, finite, no division -> pass
  B2 :28  tied documents come back in input order, same result twice -> pass

claude_sessions/lexical.py
  X1 :139 NFC query and NFD document never match (no Unicode normalisation) -> open
  X2 :139 U+00AD soft hyphen splits a word ("inter" + "net") -> open
  X3 :127 tokens_estimate: None and short text floor at 1, ASCII counts len // 4 -> pass

Pinned, reporting only (not xfailed, an existing test pins the behaviour):
  - instants.py:32-35 a year-9999 reset with a west offset is no wait, not a wait:
    test_gaps_core_domain_instants.py:164-165 (fail-open reading, owner to confirm).
  - bm25.py:17-18 a non-str query or text raises: test_gaps_infra_search_bm25.py:281.
  - levels.py:47 a non-numeric string raises: test_gaps_core_context_levels.py:62.
  - Ref extra key raises ValueError: test_gaps27_core_domain_entities_b.py:76.
  - instants.ahead(iso, None) is no wait: test_gaps_core_domain_instants.py:408.

Owner questions (no test written):
  - '+0530' (no colon, not RFC 3339) is None on the 3.10 interpreter used here; not
    verified on 3.11+.
  - tokens_estimate counts code points: 60 CJK characters estimate as 15 tokens, which
    under-counts a token budget for CJK text.
  - Ref.id accepts whitespace-only and control characters (values.py:59).
  - str.lower folds U+212A (Kelvin sign) to ASCII k (lexical.py:139): NFKC-equivalent, so
    probably intended.

Nothing here reads the clock, the OS, a file, the network or a credential path. Every
value is built in the test. Non-ASCII text is written as escapes so the file is ASCII.
"""

import math
import unicodedata
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.context import levels as P
from archeus.core.domain import instants
from archeus.core.domain.values import Ref
from archeus.infra.search import bm25
from claude_sessions import lexical

UTC = timezone.utc
NOW = datetime(2026, 9, 26, 10, 0, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
CAFE_NFC = unicodedata.normalize('NFC', 'café')
CAFE_NFD = unicodedata.normalize('NFD', 'café')


# ── instants.py ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'instants.py:18 - 7 or 9 fractional digits (RFC 3339 nanoseconds, which Go emits) '
    'read as no instant on the 3.10 interpreter, so the reset becomes "no wait"'))
@pytest.mark.parametrize('text', [
    '2026-09-26T10:00:01.1234567Z',
    '2026-09-26T10:00:01.123456789Z',
])
def test_nanosecond_fraction_is_read_as_the_instant_it_is(text):
    assert instants.instant(text) is not None
    assert instants.ahead(text, NOW) == {
        'at': '2026-09-26T10:00:01.123Z', 'key': '2026-09-26T10:00:01.123Z'}


@pytest.mark.xfail(strict=True, reason=(
    'instants.py:46 - a naive now raises TypeError at the comparison; the module rule '
    '(T-106 r4) is that a naive value is UTC, so it should be read as UTC'))
def test_a_naive_now_is_read_as_utc_not_a_comparison_error():
    naive_now = datetime(2026, 9, 26, 10, 0)
    assert instants.ahead('2026-09-26T11:00:00Z', naive_now) == {
        'at': '2026-09-26T11:00:00.000Z', 'key': '2026-09-26T11:00:00.000Z'}


def test_an_offset_other_than_z_is_kept_as_written_and_keyed_in_utc():
    assert instants.instant('2026-09-26T15:30:00+05:30') == datetime(2026, 9, 26, 10, 0, tzinfo=UTC)
    assert instants.ahead('2026-09-26T15:30:00+05:30', NOW) is None
    assert instants.ahead('2026-09-26T15:30:00+05:30', EPOCH) == {
        'at': '2026-09-26T15:30:00.000+05:30', 'key': '2026-09-26T10:00:00.000Z'}


def test_keys_sort_in_time_order_across_mixed_zones():
    readings = [
        '2026-09-26T12:00:00.000+02:00',     # 10:00:00.000Z
        '2026-09-26T09:59:59.999Z',
        '2026-09-26T10:00:00.500-03:00',     # 13:00:00.500Z
        '2026-09-26T10:00:00.001Z',
    ]
    by_key = sorted(readings, key=lambda r: instants.ahead(r, EPOCH)['key'])
    by_time = sorted(readings, key=instants.instant)
    assert by_key == by_time


def test_a_wall_time_in_a_dst_gap_with_an_explicit_offset_needs_no_local_zone():
    # 02:30 does not exist on 2026-03-08 in US Eastern time; the offset makes it unambiguous.
    day_start = datetime(2026, 3, 8, 0, 0, tzinfo=UTC)
    assert instants.ahead('2026-03-08T02:30:00-05:00', day_start) == {
        'at': '2026-03-08T02:30:00.000-05:00', 'key': '2026-03-08T07:30:00.000Z'}


def test_a_written_reset_reads_back_as_the_same_reset():
    first = instants.ahead('2026-09-26T12:00:01.250+02:00', EPOCH)
    assert first is not None
    assert instants.ahead(first['at'], EPOCH) == first
    assert instants.instant(first['at']) == instants.instant(first['key'])


# ── values.py ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('wire', [
    ['task', 'x'],
    'task/x',
    None,
    {1: 'task', 'id': 'x'},
    {'kind': 'task', 'id': True},
    {'kind': 'task', 'id': 7},
], ids=['list', 'string', 'none', 'int-key', 'bool-id', 'int-id'])
def test_ref_from_wire_refuses_anything_that_is_not_a_kind_and_id_pair(wire):
    with pytest.raises(ValueError):
        Ref.from_wire(wire)


def test_ref_is_frozen():
    ref = Ref('task', 'x')
    with pytest.raises(FrozenInstanceError):
        ref.id = 'y'


# ── levels.py ─────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'levels.py:47 - a bool signal is scored as 1.0 (bool is an int) instead of refused; '
    'latent: assemble.py:379 builds only float signals today'))
def test_a_bool_signal_is_refused_not_scored_as_one():
    with pytest.raises((TypeError, ValueError)):
        P.relevance({'lex': True})


@pytest.mark.xfail(strict=True, reason=(
    'levels.py:47 - a NaN or inf signal propagates into the score and poisons the ranking; '
    'latent: bm25 scores are finite today'))
@pytest.mark.parametrize('value', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_a_non_finite_signal_is_refused_not_propagated(value):
    with pytest.raises(ValueError):
        P.relevance({'lex': value})


# ── bm25.py ───────────────────────────────────────────────────────────────────

def test_identical_documents_with_no_match_score_zero_and_finite():
    docs = {'x': 'alpha beta', 'y': 'alpha beta', 'z': 'alpha beta'}
    res = bm25.normalised('zeta', docs)
    assert {k: v[0] for k, v in res.items()} == {'x': 0.0, 'y': 0.0, 'z': 0.0}
    assert all(math.isfinite(v[0]) for v in res.values())
    assert {k: v[1] for k, v in res.items()} == {'x': [], 'y': [], 'z': []}


def test_tied_documents_come_back_in_input_order_and_the_same_way_twice():
    docs = {'m': 'alpha', 'a': 'alpha', 'z': 'alpha'}
    first = bm25.normalised('alpha', docs)
    assert list(first) == ['m', 'a', 'z']
    assert list(bm25.normalised('alpha', docs)) == list(first)


# ── lexical.py ────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'lexical.py:139 - no Unicode normalisation: NFD "cafe" + U+0301 tokenises to cafe, '
    'NFC "caf" + U+00E9 to caf, so the same word never matches'))
def test_an_nfc_query_matches_an_nfd_document():
    res = bm25.normalised(CAFE_NFC, {'a': CAFE_NFD})
    assert res['a'][0] == 1.0


@pytest.mark.xfail(strict=True, reason=(
    'lexical.py:139 - U+00AD soft hyphen is not a word character, so inter-U+00AD-net '
    'splits into inter and net and "internet" never matches'))
def test_a_soft_hyphen_inside_a_word_does_not_split_it():
    assert lexical.tokenize('inter­net') == {'internet'}


def test_tokens_estimate_floors_at_one_and_counts_ascii_by_four():
    assert lexical.tokens_estimate(None) == 1
    assert lexical.tokens_estimate('') == 1
    assert lexical.tokens_estimate('abc') == 1
    assert lexical.tokens_estimate('a' * 400) == 100
