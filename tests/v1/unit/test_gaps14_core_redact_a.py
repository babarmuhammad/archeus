"""T-1483: the key-state branches of `archeus/core/redact.py` (last_mark, _short,
after, scrub) that test_redact_red_team.py and test_gaps3_core_redact.py do not
reach directly. Pure functions, no fixtures. The PEM markers are built from two
halves so this file holds no whole marker line; the key bodies are obvious fakes."""

from archeus.core import redact as R

BEGIN = '-----BEGIN ' + 'RSA PRIVATE KEY-----'
END = '-----END ' + 'RSA PRIVATE KEY-----'


def test_last_mark_is_the_last_marker_in_upper_case():
    assert R.last_mark('no marker here') is None
    assert R.last_mark(BEGIN + '\nAQID\n' + END) == 'END'
    assert R.last_mark(END + '\nAQID\n' + BEGIN) == 'BEGIN'
    assert R.last_mark(BEGIN.replace('BEGIN', 'begin')) == 'BEGIN'


def test_short_is_false_for_nothing_and_true_for_base64_lines_only():
    assert R._short('') is False
    assert R._short('  \n\t ') is False
    assert R._short('QUJDREVGR0hJSktM\nAQIDBA==') is True
    assert R._short('stderr') is False
    assert R._short('Stderr') is True


def test_after_begin_opens_the_channel_whatever_the_state_was():
    assert R.after('stderr', 'json', 'BEGIN') == 'json'
    assert R.after(None, 'stderr', 'BEGIN') == 'stderr'


def test_after_end_closes_a_key_of_its_own_channel_and_none_stays_none():
    assert R.after(None, 'json', 'END') is None
    assert R.after('json', 'json', 'END') is None


def test_after_without_a_marker_keeps_the_state_when_there_is_no_text():
    assert R.after('json', 'json', None, None) == 'json'
    assert R.after(None, 'json', None, 'some text') is None


def test_scrub_without_an_open_key_uses_the_plain_redaction_it_is_given():
    assert R.scrub('hello', None, plain='X') == ('X', None)
    assert R.scrub('hello', None) == (R.redact('hello'), None)
