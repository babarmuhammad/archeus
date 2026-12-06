import pytest

from claude_sessions import health


@pytest.mark.parametrize('word', ['cscript', 'wscript', 'mshta', 'osascript', 'pythonw', 'dotnet'])
def test_windows_and_macos_interpreters_are_never_proposed(word):
    assert health._EXEC_FIRST_WORD.fullmatch(word), word
