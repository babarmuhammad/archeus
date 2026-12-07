import pytest

from archeus.core.knowledge import ingest
from archeus.core.knowledge import passes
from archeus.core.redact import redact

GH = 'ghp_' + 'Ab3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5'
SPLIT = 'ghp_Ab3dE5fG7hI9', 'jK1lM3nO5pQ7rS9tU1vW3xY5'


@pytest.mark.parametrize('brk', ['\n', '\r\n', '\n    ', '\n\t'])
def test_token_split_by_a_break_is_redacted_whole(brk):
    text = 'the token is %s%s%s use it' % (SPLIT[0], brk, SPLIT[1])
    assert redact(text) == 'the token is [redacted] use it'


def test_prose_line_breaks_come_out_byte_identical():
    text = 'first line of notes\nsecond line, no secret here\r\nthird: plain words\n'
    assert redact(text) == text


class _Homes:
    _key_rx = None
    keys = {}
    patterns = []


def test_a_megabyte_of_prose_and_code_without_a_secret_comes_back_unchanged():
    prose = ('The quick brown fox jumps over the lazy dog and keeps going\n' * 17000)[:1_000_000]
    code = ('    value = compute(alpha, beta_gamma) + other_thing\n' * 20000)[:1_000_000]
    assert redact(prose) == prose
    assert redact(code) == code


def test_knowledge_prompt_line_never_carries_the_split_tail():
    out = passes._line('the token is %s\n%s use it' % SPLIT, _Homes())
    assert SPLIT[1] not in out and SPLIT[0] not in out
    assert out == 'the token is [redacted] use it'


def test_meeting_name_from_heading_is_redacted_and_capped(tmp_path):
    f = tmp_path / '2026-12-01 standup.md'
    f.write_text('# Standup %s\n\nnotes\n' % GH, encoding='utf-8')
    got = ingest.read_notes(str(f), '2026-12-01')
    assert GH not in got['name'] and 'Ab3dE5' not in got['name']
    assert got['name'] == 'Standup [redacted]'


def test_meeting_name_is_capped_at_200_characters(tmp_path):
    f = tmp_path / 'long.md'
    f.write_text('# ' + 'x' * 1_000_000 + '\n', encoding='utf-8')
    got = ingest.read_notes(str(f), '2026-12-01')
    assert len(got['name']) == 200
