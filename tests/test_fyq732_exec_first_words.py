import pytest

from claude_sessions import health


@pytest.mark.parametrize('word', [
    'powershell', 'pwsh', 'cmd', 'make', 'cmake', 'npx', 'pnpm', 'yarn', 'bun',
    'deno', 'pip', 'pip3', 'go', 'java', 'gcc'])
def test_code_running_first_word_is_never_proposed(word):
    assert health._EXEC_FIRST_WORD.fullmatch(word), word
