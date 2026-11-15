"""T-2180 (P20): defect probes for archeus/infra/search/bm25.py and the tokeniser it scores with.

Every probe is a plain user query or a stored document; no probe feeds a non-string
or any input only an internal caller could send. Pins already in
test_gaps_infra_search_bm25.py, test_gaps27_core_instants_search_b.py,
test_gaps27_infra_db_writer_a.py and test_gaps13_lexical_a.py are not repeated.

Confirmed defects (strict xfail; each fails at its assert under --runxfail):
- test_a_non_ascii_letter_is_not_a_word_break: claude_sessions/lexical.py:20 _WORD is ASCII-only, so "Zurich" with u-umlaut splits to "z"+"rich" and matches "rich"
- test_a_dotted_capital_i_stays_in_its_word: claude_sessions/lexical.py:30 lower() yields U+0307 which _WORD splits on, so "Istanbul" never matches "istanbul"
- test_a_capital_run_is_a_camel_boundary: claude_sessions/lexical.py:21 _CAMEL needs a lowercase before the capital, so "HTTPServer" does not split to "server"
- test_a_zero_width_space_separates_two_words: claude_sessions/lexical.py:29 the Cf filter deletes U+200B, joining "alpha" and "beta" into one token

Untested but correct, kept as plain pins:
- test_repeating_a_query_word_changes_no_score: archeus/infra/search/bm25.py:17 query_tokens is a set
- test_punctuation_around_a_query_word_is_ignored: claude_sessions/lexical.py:20,30 _WORD drops punctuation
- test_separator_style_of_a_query_does_not_change_the_match: claude_sessions/lexical.py:21,31 camel and separator split
- test_a_possessive_apostrophe_leaves_the_stem_matchable: claude_sessions/lexical.py:20,30 "Bob's" splits to "bob" and "s"
- test_stop_words_match_in_any_case: claude_sessions/lexical.py:30,52-54 lower() before the STOPWORDS check
- test_a_hyphenated_word_in_a_document_matches_its_part: claude_sessions/lexical.py:20 hyphen is a separator
- test_a_zero_width_joiner_inside_a_word_does_not_split_it: claude_sessions/lexical.py:29 Cf filter removes U+200D
- test_a_number_is_a_content_word: claude_sessions/lexical.py:20 digits are in _WORD
"""

import pytest

from archeus.infra.search import bm25

XFAIL_ZURICH = ('claude_sessions/lexical.py:20 _WORD is ASCII-only: the u-umlaut in "Zurich" '
                'splits the word into "z" and "rich", so a document about rich people matches')
XFAIL_DOTTED_I = ('claude_sessions/lexical.py:30 lower() turns capital dotted I into I plus U+0307, '
                  'and _WORD splits on the combining mark, so "Istanbul" never matches "istanbul"')
XFAIL_CAMEL = ('claude_sessions/lexical.py:21 _CAMEL needs a lowercase letter before the capital, '
               'so an acronym run like "HTTPServer" is one token and "server" never matches it')
XFAIL_ZWSP = ('claude_sessions/lexical.py:29 the Cf filter deletes U+200B, so a zero-width space '
              'between two words joins them into one token and neither word matches')


# -- confirmed defects -------------------------------------------------------

@pytest.mark.xfail(strict=True, reason=XFAIL_ZURICH)
def test_a_non_ascii_letter_is_not_a_word_break():
    """A user query "Zurich" with u-umlaut must retrieve documents that contain
    that word, and must not retrieve "rich" in unrelated text. Today the
    non-ASCII letter acts as a separator, so the fragment "rich" matches a
    document that never mentions the city. Fix by dropping or folding
    non-ASCII letters rather than splitting on them; either way the document
    below has no word in common with the query and must score zero."""
    docs = {'a': 'rich people in Paris', 'b': 'Z\u00fcrich office'}
    res = bm25.normalised('Z\u00fcrich', docs)
    assert res['a'] == (0.0, [])


@pytest.mark.xfail(strict=True, reason=XFAIL_DOTTED_I)
@pytest.mark.parametrize('query, doc', [
    ('Istanbul', '\u0130stanbul trip notes'),
    ('\u0130stanbul', 'istanbul trip notes'),
], ids=['ascii-query', 'dotted-query'])
def test_a_dotted_capital_i_stays_in_its_word(query, doc):
    """Istanbul is spelled with a dotted capital I in Turkish text, and users type
    it with an ordinary I. Both spellings name one word, so each must match the
    other. Today lowercasing the dotted I adds a combining dot that splits the
    word into "i" and "stanbul" on both sides."""
    res = bm25.normalised(query, {'a': doc, 'b': 'other'})
    assert res['a'] == (1.0, ['istanbul'])


@pytest.mark.xfail(strict=True, reason=XFAIL_CAMEL)
@pytest.mark.parametrize('word, doc', [
    ('server', 'HTTPServer config'),
    ('parser', 'XMLParser config'),
], ids=['http-server', 'xml-parser'])
def test_a_capital_run_is_a_camel_boundary(word, doc):
    """The tokeniser documents camelCase splits ('UserPromptHook' gives 'user' and
    'prompt'). An acronym followed by a word, as in HTTPServer or XMLParser, is
    the same identifier shape and should split at the last capital. Today the
    run stays whole and the word the user types is not found."""
    res = bm25.normalised(word, {'a': doc, 'b': 'other'})
    assert res['a'] == (1.0, [word])


@pytest.mark.xfail(strict=True, reason=XFAIL_ZWSP)
def test_a_zero_width_space_separates_two_words():
    """A zero-width space is a word break in pasted web text, as NUL is a separator
    in test_gaps_infra_search_bm25.py. The Cf filter deletes it, so 'alpha' and
    'beta' merge into one token and a query for 'alpha' misses the document.
    The soft hyphen, which is meant to be invisible inside a word, is pinned
    separately and must keep being deleted."""
    res = bm25.normalised('alpha', {'a': 'alpha\u200bbeta', 'b': 'gamma'})
    assert res['a'] == (1.0, ['alpha'])


# -- untested but correct: plain pins ----------------------------------------

def test_repeating_a_query_word_changes_no_score():
    """query_tokens is a set, so 'alpha alpha beta' weighs each word once. Count
    the query words instead of taking a set and every score here shifts."""
    docs = {'a': 'alpha beta', 'b': 'beta gamma', 'c': 'alpha'}
    assert bm25.normalised('alpha alpha beta', docs) == bm25.normalised('alpha beta', docs)


@pytest.mark.parametrize('query', ['alpha!', '"alpha"', 'alpha,', '(alpha)'],
                         ids=['bang', 'quoted', 'comma', 'parens'])
def test_punctuation_around_a_query_word_is_ignored(query):
    docs = {'a': 'alpha beta', 'b': 'beta'}
    assert bm25.normalised(query, docs) == bm25.normalised('alpha', docs)


@pytest.mark.parametrize('query', ['user-prompt', 'user_prompt', 'user prompt', 'UserPrompt'],
                         ids=['hyphen', 'snake', 'spaced', 'camel'])
def test_separator_style_of_a_query_does_not_change_the_match(query):
    res = bm25.normalised(query, {'a': 'UserPromptHook fires', 'b': 'unrelated'})
    assert res['a'] == (1.0, ['prompt', 'user'])


def test_a_possessive_apostrophe_leaves_the_stem_matchable():
    res = bm25.normalised("Bob's", {'a': 'Bob went home', 'b': 'Alice'})
    assert res['a'] == (1.0, ['bob'])


def test_stop_words_match_in_any_case():
    """The stop-word filter runs after lowercasing, so a capitalised stop-word
    query is as empty as a lowercase one. The lowercase case is already pinned."""
    docs = {'a': 'the quick fox is what it is', 'b': 'fox'}
    res = bm25.normalised('THE Is WHAT', docs)
    assert res == {'a': (0.0, []), 'b': (0.0, [])}


def test_a_hyphenated_word_in_a_document_matches_its_part():
    res = bm25.normalised('mail', {'a': 'e-mail sent', 'b': 'x'})
    assert res['a'] == (1.0, ['mail'])


def test_a_zero_width_joiner_inside_a_word_does_not_split_it():
    res = bm25.normalised('internet', {'a': 'inter\u200dnet', 'b': 'x'})
    assert res['a'] == (1.0, ['internet'])


def test_a_number_is_a_content_word():
    res = bm25.normalised('2024', {'a': 'released in 2024', 'b': 'released'})
    assert res['a'] == (1.0, ['2024']) and res['b'] == (0.0, [])
