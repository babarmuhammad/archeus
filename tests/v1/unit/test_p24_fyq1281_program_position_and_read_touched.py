"""P24 fyq1281 (triage r62-a T-2635, T-2634).

A delete word (rm, del, Remove-Item ...) counts as a program only where a program can stand: the first
word of a command, after a shell separator, or after a wrapper (sudo, cmd /c, powershell -c, find -exec).
A delete word that is an argument (git rm, cp -r src/del) is not a recursive delete.

Files only read (Read) are not "Files touched" in the context digest: OWNER item, see the xfail below.
"""

import json

import pytest

from archeus.core.application import executions as X
from claude_sessions import context_inject as ci

NOT_A_PROGRAM = ['git rm -r --cached x', 'cp -r src/del build/']
STILL_DESTRUCTIVE = [
    'ls && rm -r x',
    'ls; rm -r x',
    'sudo rm -r -f x',
    'cmd /c rd /s /q x',
    'env FOO=1 rm -r x',
    'find . -exec rm -rf {} \\;',
    'powershell -c "Remove-Item -Recurse x"',
    'FOO=1 rm -r x',
    'wsl rm -r x',
    "su -c 'rm -r x'",
    'ionice -c3 rm -r x',
    '/bin/rm -r x',
    'git status && rm -r x',
]


@pytest.mark.parametrize('command', NOT_A_PROGRAM)
def test_a_delete_word_used_as_an_argument_is_not_a_recursive_delete(command):
    assert X._recursive_delete('Bash', {'command': command}) is None


@pytest.mark.parametrize('command', STILL_DESTRUCTIVE)
def test_a_delete_program_after_a_separator_or_wrapper_stays_destructive(command):
    assert X._recursive_delete('Bash', {'command': command}) is not None


def _jsonl(tmp_path, lines):
    path = tmp_path / 'session.jsonl'
    path.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
    return str(path)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a Read-only file is listed under Files touched; dropping Read from _DIGEST_FILE_TOOLS '
    'breaks tests/v1/unit/test_p24_fyq1234_context_digest.py (pins /p/readpath.py from a Read). '
    'Recommendation: owner decides; if Read goes, update that pin in the same change.'))
def test_a_file_only_read_is_not_listed_as_touched(tmp_path):
    path = _jsonl(tmp_path, [
        {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'id': 'r', 'name': 'Read', 'input': {'file_path': '/p/read_only.py'}}]}},
        {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'id': 'e', 'name': 'Edit', 'input': {'file_path': '/p/edited.py'}}]}},
    ])
    digest = ci._digest(path)
    assert '/p/edited.py' in digest
    assert '/p/read_only.py' not in digest
