import pytest

from archeus.core.application import executions as X
from archeus.core.redact import redact


@pytest.mark.parametrize('text, out', [
    # T-2643 F1: the value is the whole non-space run, so a `#` or `%` cut no longer hides a digit
    ('password=\nabc:x#1\n', 'password=\n[redacted]\n'),
    ('token:\nab%cd1\n', 'token:\n[redacted]\n'),
    # T-2643 F2: `:` joins a wrapped value like the other value characters, so the tail is masked
    ('New password=hunter\nabc:\ndef\n', 'New password=[redacted]\n'),
    # controls: a key line without a digit, a heading and key-value prose stay unmasked
    ('password=\nHOST=local and words\n', 'password=\nHOST=local and words\n'),
    ('api_key:\nNote: see ticket 7 for the reset.\n', 'api_key:\nNote: see ticket 7 for the reset.\n'),
    ('password=\n# Heading with words\n', 'password=\n# Heading with words\n'),
])
def test_wrapped_value_is_masked_whole(text, out):
    assert redact(text) == out


@pytest.mark.xfail(strict=True, reason='OWNER: a non-ASCII first letter never starts a wrap, _WRAP '
                   'in redact.py (outside the claimed lines) admits ASCII token starts only')
def test_wrapped_cyrillic_value_is_masked():
    text = 'password=\n\u043a\u043b\u044e\u0447\u0435\u0432\u0430\u044f\n'
    assert redact(text) == 'password=\n[redacted]\n'


@pytest.mark.parametrize('command', [
    '[Directory]::Delete("C:\\Program Files (x86)\\app", $true)',
    '[System.IO.Directory]::Delete("C:\\Program Files (x86)\\app", $true)',
    'fs.rmSync("C:\\\\Program Files (x86)\\\\node_modules", {recursive: true})',
    'fs.rm("C:/Program Files (x86)/x", {recursive: true, force: true})',
])
@pytest.mark.parametrize('tool', ['PowerShell', 'Monitor', 'Workflow'])
def test_recursive_call_with_parenthesis_in_path_is_destructive(tool, command):
    assert X._recursive_delete(tool, {'command': command}) is not None


@pytest.mark.parametrize('command', [
    '[System.IO.Directory]::Delete("C:\\Program Files (x86)\\x", $false)',
    '[Directory]::Delete("C:\\app")',
    'fs.rmSync("C:/Program Files (x86)/x")',
    'fs.rmSync("C:/Program Files (x86)/x", {force: true})',
])
@pytest.mark.parametrize('tool', ['PowerShell', 'Monitor', 'Workflow'])
def test_non_recursive_call_with_parenthesis_in_path_is_not_destructive(tool, command):
    assert X._recursive_delete(tool, {'command': command}) is None
