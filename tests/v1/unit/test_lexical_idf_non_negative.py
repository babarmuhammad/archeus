"""T-3198: claude_sessions/lexical.py `idf` must keep the promise in its own docstring.

The docstring says the Lucene form "stays positive". It did not. The unknown
corpus-size spelling (`n = math.inf`) is mapped to `n = 1`, so a term held by two
or more documents weighed `log(1 + (1 - c + 0.5) / (c + 0.5))` — with c = 20 that
is about -2.33 — and for any finite `n` a document frequency above `n` did the
same thing (`idf({'x': 5}, 2)['x']` was about -0.79). A negative term weight turns
"this word is in every document" into a reason to *demote* the entity, which is
exactly the failure mode the docstring records the owner as rejecting on 14 Nov
2026. Neither caller reaches it today (`claude_sessions/recall.py:51` and
`archeus/infra/search/bm25.py:23` both count `df` and `n` over the same set), so
this is a contract clamp, not a live-user fix.

Probes:
1. RED    unknown corpus: every weight of `idf({'the': 20, 'rare': 1}, inf)` >= 0.0
2. RED    over-counted df: every weight of `idf({'x': 5, 'y': 1}, 2)` >= 0.0, and the
          `math.isfinite` boundary pinned by tests/test_gaps13_lexical_a.py:19-23
          still holds for the same input
3. RED    the sweep as the contract reads: `n` in 1..24 and `c` in 0..n+5, plus
          `n = math.inf` — every weight finite and >= 0.0
4. GREEN  the ordering the docstring *does* keep: rare strictly outweighs common,
          and common stays small and non-negative (the November decision)
5. GREEN  no value a real caller produces changes: exact numbers captured from the
          implementation BEFORE the fix and quoted in the card report
6. GREEN  the consumer `archeus.infra.search.bm25.normalised` is unchanged
7. GREEN  `bm25` with a clamped-to-zero idf entry still returns today's floor

Pure functions over strings and numbers: no fixtures, no database, no model, no
subprocess, no network, no files, no clock — nothing here needs the Sandbox from
tests/harness.py, because `lexical` and `infra/search/bm25.py` read no config home.
"""

import math

import pytest

from archeus.infra.search import bm25
from claude_sessions import lexical

INF = math.inf

# Values captured from the implementation BEFORE the clamp was added, by running
# it (`timeout 600 python /work/scratch/q175_capture_prefix.py`), not by
# recomputing the formula inside this file — recomputing here would assert nothing.
PREFIX_IDF_N5 = {'rare': 1.3862943611198906,
                 'mid': 0.8754687373538999,
                 'the': 0.0870113769896297}
PREFIX_IDF_N7 = {'a': 2.772588722239781,
                 'b': 0.8266785731844679}
PREFIX_NORMALISED = {'a': (1.0, ['cache', 'token']),
                     'b': (0.0, []),
                     'c': (0.38427688897438067, ['token'])}


def _fail(tok, weight, df, n):
    """The one assertion of the red probes, with the input in the message."""
    assert weight >= 0.0 and math.isfinite(weight), (
        'idf(%r, %r)[%r] = %r is negative or non-finite: the docstring promises '
        'the Lucene weight stays positive' % (df, n, tok, weight))


# ── 1-3. the contract the docstring states ─────────────────────────────────

def test_idf_is_non_negative_when_the_corpus_size_is_unknown():
    """Probe 1 (RED before the fix): `n = math.inf` is "corpus size unknown", the
    case the `n < math.inf` test special-cases. Before the fix 'the' came back as
    -2.3272777055844176 while 'rare' was positive: a term in every document was a
    reason to demote, not a small weight."""
    df = {'the': 20, 'rare': 1}
    weights = lexical.idf(df, INF)
    for tok, weight in weights.items():
        _fail(tok, weight, df, INF)


def test_idf_is_non_negative_when_df_is_counted_over_a_wider_set_than_n():
    """Probe 2 (RED before the fix): df counted over more entities than `n` counts
    documents — the mistake recall.py's comment says was fixed once for
    invalidated facts. Before the fix `idf({'x': 5}, 2)['x']` was
    -0.6061358035703156 (the card quotes it as ~-0.79; measured, it is -0.6061)."""
    df = {'x': 5, 'y': 1}
    weights = lexical.idf(df, 2)
    for tok, weight in weights.items():
        _fail(tok, weight, df, 2)


def test_idf_is_non_negative_over_every_n_and_every_df_a_caller_can_hand_it():
    """Probe 3: the contract as stated, not the two examples. Every `n` in 1..24
    with every `c` in 0..n+5, plus the unknown-corpus arm, one loop and one
    assertion, `n`/`c` in the failure message."""
    for n in list(range(1, 25)) + [INF]:
        for c in range(0, (30 if n == INF else n + 6)):
            _fail('t', lexical.idf({'t': c}, n)['t'], {'t': c}, n)


def test_df_above_n_stays_finite_as_the_existing_boundary_test_pins_it():
    """Probe 2b: the same input tests/test_gaps13_lexical_a.py:19-23 pins
    (`test_df_above_n_is_finite_boundary`) must stay green on its own terms — that
    file is not edited by this card, so the clamp has to keep its `isfinite`
    assertion true rather than make it true by accident."""
    assert math.isfinite(lexical.idf({'x': 5}, 2)['x'])


# ── 4-7. what the clamp must not change ───────────────────────────────────

def test_a_rare_term_still_outranks_a_term_in_every_document():
    """Probe 4 (the November decision): the clamp may floor the common term, it may
    not flatten the ranking. `idf({'rare': 1, 'the': 40}, 40)` — the whole store
    holds 'the' — gives 'rare' 3.3081069585961433 and 'the' 0.012270092591814401:
    positive, small, and far below the rare term."""
    weights = lexical.idf({'rare': 1, 'the': 40}, 40)
    assert weights['the'] >= 0.0
    assert weights['rare'] > weights['the']
    assert weights['the'] < weights['rare'] / 5


@pytest.mark.parametrize('df, n, expected', [
    ({'rare': 1, 'mid': 2, 'the': 5}, 5, PREFIX_IDF_N5),
    ({'a': 0, 'b': 3}, 7, PREFIX_IDF_N7),
], ids=['n5-three-terms', 'n7-zero-and-three'])
def test_weights_a_real_caller_produces_are_unchanged(df, n, expected):
    """Probe 5: with `c <= n` and a finite `n` — the only region both real callers
    walk — the values equal the pre-fix implementation to 1e-12. Every entry
    is an exact literal captured before the fix, so removing `min` or `max` from
    `idf` while also changing the formula lands here."""
    assert lexical.idf(df, n) == pytest.approx(expected, rel=1e-12)


def test_the_scorer_consumer_returns_the_same_result_as_before():
    """Probe 6: the interface that reuses this scorer
    (`archeus/infra/search/bm25.py:8`) — the context engine's only retrieval gate.
    Same ranking, same matched words, same normalised scores to 1e-9, with the
    numbers captured from the pre-fix implementation."""
    res = bm25.normalised('token cache', {'a': 'token cache refresh',
                                          'b': 'unrelated prose',
                                          'c': 'token bucket'})
    assert {k: v[1] for k, v in res.items()} == \
        {k: v[1] for k, v in PREFIX_NORMALISED.items()}
    for key, (score, words) in PREFIX_NORMALISED.items():
        assert res[key][0] == pytest.approx(score, abs=1e-9)
        assert res[key][1] == words
    assert res['a'][0] > res['c'][0] > res['b'][0]


def test_a_term_clamped_to_zero_still_scores_the_floor_and_never_wins():
    """Probe 7: `bm25` takes `w = max(idf.get(t, 0.0), floor)` (lexical.py:98 in this
    snapshot), so a
    term that now lands on exactly 0.0 instead of a negative number behaves the way
    tests/test_gaps13_lexical_a.py:26-28 already pins for an unknown term — it
    contributes the floor, and with the callers' floor of 0.0 it contributes
    nothing, so a document holding only common words cannot beat one holding a
    rare word. Numbers captured from the pre-fix implementation."""
    common_only = lexical.bm25({'common'}, {'common'}, {'common': 0.0}, 0.5, 3, 3)
    empty_floor = lexical.bm25({'common'}, {'common'}, {'common': 0.0}, 0.0, 3, 3)
    rare_hit = lexical.bm25({'common', 'rare'}, {'rare'}, {'common': 0.0, 'rare': 3.0},
                            0.0, 3, 3)
    assert common_only == pytest.approx(0.5)
    assert empty_floor == 0.0
    assert rare_hit == pytest.approx(3.0)
    assert empty_floor < rare_hit
