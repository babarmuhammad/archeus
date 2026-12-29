"""PROPOSED-175-8 (Qwen card): lexical.idf must stay non-negative, as its docstring
promises. The Lucene form goes negative when a document frequency exceeds the
document count (df > n), e.g. idf({'x': 5}, 2) is about -0.61."""

from claude_sessions import lexical


def test_fyq636_idf_stays_positive_when_df_exceeds_n():
    assert lexical.idf({'x': 5}, 2)['x'] > 0


def test_fyq636_idf_consistent_counts_unchanged():
    # A term in every document keeps the small positive Lucene weight.
    assert lexical.idf({'x': 3}, 3)['x'] > 0
    assert lexical.idf({'x': 1}, 3)['x'] > lexical.idf({'x': 3}, 3)['x']
