import io

from claude_sessions import hookrules


def test_bufferless_text_stream_with_a_lone_surrogate_still_parses():
    assert hookrules.read_stdin_json(io.StringIO('{"a": "\udcff"}')) == {'a': '\udcff'}


def test_bufferless_text_stream_with_bom_still_parses():
    assert hookrules.read_stdin_json(io.StringIO('\ufeff{"a": 1}')) == {'a': 1}
