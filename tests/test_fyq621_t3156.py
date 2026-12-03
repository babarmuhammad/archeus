import io

from claude_sessions import transcripts


def test_a_last_line_of_exactly_max_line_characters_without_newline_is_kept(monkeypatch):
    monkeypatch.setattr(transcripts, 'MAX_LINE', 8)
    text = 'ab\n' + 'x' * 7 + '\n' + 'y' * 8 + '\n' + 'abcdefgh'
    assert list(transcripts.capped_lines(io.StringIO(text))) == [
        'ab\n', 'x' * 7 + '\n', 'abcdefgh']
