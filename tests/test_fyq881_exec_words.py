import pytest

from claude_sessions import health


@pytest.mark.parametrize('word', ['mksh', 'xonsh', 'rc'])
def test_shells_missing_from_the_exec_list_are_never_proposed(word):
    assert health._EXEC_FIRST_WORD.fullmatch(word), word
