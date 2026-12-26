"""P24 fyq1272 (security, fyq1270 F2): the recursive-delete floor also names a .NET Directory.Delete(path, $true)
and a node fs.rm / rmSync / rmdirSync / promises.rm with recursive: true. A plain Directory.Delete(path) or
fs.rmSync(path) without the recursive option stays allowed."""

import pytest

from archeus.core.application import executions as X

RECURSIVE = [
    "powershell -c \"[System.IO.Directory]::Delete('x', $true)\"",
    'pwsh -c "[IO.Directory]::Delete(\\"x\\",$true)"',
    "node -e \"require('fs').rmSync('x',{recursive:true})\"",
    "node -e \"fs.rmSync('x', { recursive: true, force: true })\"",
    "node -e \"fs.rmdirSync('x',{recursive:true})\"",
    "node -e \"fs.promises.rm('x', { recursive: true })\"",
]
CONTROLS = [
    "powershell -c \"[System.IO.Directory]::Delete('x')\"",
    "powershell -c \"[System.IO.Directory]::Delete('x', $false)\"",
    "node -e \"require('fs').rmSync('x')\"",
    "node -e \"fs.rmSync('x', {force:true})\"",
    'cat Delete.txt',
]


@pytest.mark.parametrize('command', RECURSIVE)
def test_a_dotnet_or_node_recursive_delete_is_destructive(command):
    assert X._recursive_delete('Bash', {'command': command}) is not None


@pytest.mark.parametrize('command', CONTROLS)
def test_a_non_recursive_call_or_a_file_named_delete_stays_allowed(command):
    assert X._recursive_delete('Bash', {'command': command}) is None
