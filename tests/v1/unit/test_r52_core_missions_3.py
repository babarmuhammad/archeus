"""R52 probes for archeus/core/missions/intent.py _asked: which question an Archeus message
asked, read from the cards of the message a reply names. The row is faked through
rows.get, so no database is opened. Covered already by the intent tests that name the
reply path; this names the helper's own branches.
"""

from types import SimpleNamespace

import pytest

from archeus.core.missions import intent


def _message(author, cards):
    return SimpleNamespace(entity=SimpleNamespace(author=author, cards=cards))


@pytest.fixture
def row(monkeypatch):
    def use(message):
        monkeypatch.setattr(intent.rows, 'get', lambda conn, cls, mid: message)
        return intent._asked(None, 'msg_1')
    return use


def test_no_reply_names_no_question(row):
    assert intent._asked(None, None) is None


def test_a_message_that_is_not_there_names_no_question(monkeypatch):
    monkeypatch.setattr(intent.rows, 'get', lambda conn, cls, mid: None)
    assert intent._asked(None, 'msg_1') is None


def test_a_reply_to_a_person_names_no_question(row):
    assert row(_message('user', [{'type': 'clarification', 'ref': 'c1'}])) is None


def test_a_clarification_or_a_challenge_card_names_its_question(row):
    assert row(_message('archeus', [{'type': 'clarification', 'ref': 'c1'}])) == 'c1'
    assert row(_message('archeus', [{'type': 'challenge', 'ref': 'ch2'}])) == 'ch2'


def test_the_first_question_card_wins_and_other_cards_are_skipped(row):
    cards = [{'type': 'summary', 'ref': 's'}, {'type': 'challenge', 'ref': 'ch'},
             {'type': 'clarification', 'ref': 'c'}]
    assert row(_message('archeus', cards)) == 'ch'


def test_a_message_with_no_question_card_names_none(row):
    assert row(_message('archeus', [{'type': 'summary', 'ref': 's'}])) is None
    assert row(_message('archeus', [])) is None
